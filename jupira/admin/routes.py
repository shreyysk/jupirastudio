"""Hidden admin dashboard. Mounted under ADMIN_URL_PREFIX; nothing links here."""
from functools import wraps

from flask import abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..content import SETTINGS, SETTINGS_BY_KEY, load_settings, save_setting, seed_starter_content
from ..extensions import db, limiter
from ..models import AdminUser, BookingRequest, Client, ProcessStep, Review, Work, utcnow
from ..security import check_totp, hash_password, password_needs_rehash, verify_password
from . import bp
from .forms import ClientForm, ConfirmForm, LoginForm, PasswordChangeForm, ProcessStepForm, RequestForm, ReviewForm, WorkForm


@bp.before_request
def keep_session_short():
    # Every admin request refreshes the 30-minute (configurable) idle timeout.
    session.permanent = True


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        return view(*args, **kwargs)

    return wrapper


# ---------- sign in / out ----------

@bp.route("/login", methods=["GET", "POST"])
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"], methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        username = form.username.data.strip().lower()
        user = AdminUser.query.filter_by(username=username).first()
        password_ok = verify_password(user.password_hash if user else None, form.password.data)
        step = check_totp(user.totp_secret, form.code.data, user.last_totp_step) if (user and password_ok) else None
        if user and user.is_active and password_ok and step is not None:
            if password_needs_rehash(user.password_hash):
                user.password_hash = hash_password(form.password.data)
            user.last_totp_step = step
            user.last_login_at = utcnow()
            db.session.commit()
            session.clear()  # new session id-like state; drops anything set before sign-in
            session.permanent = True
            login_user(user, remember=False)
            current_app.logger.info("Admin sign-in: %s from %s", user.username, request.remote_addr)
            return redirect(url_for("admin.dashboard"))
        current_app.logger.warning("Failed admin sign-in for %r from %s", username, request.remote_addr)
        # Same message whatever was wrong, so it does not reveal which part failed.
        flash("Those details did not work. Check the username, password and code.", "error")
    return render_template("admin/login.html", form=form)


@bp.post("/logout")
@admin_required
def logout():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    logout_user()
    session.clear()
    return redirect(url_for("admin.login"))


@bp.route("/account", methods=["GET", "POST"])
@admin_required
def account():
    form = PasswordChangeForm()
    if form.validate_on_submit():
        user = current_user._get_current_object()
        step = check_totp(user.totp_secret, form.code.data, user.last_totp_step)
        if not verify_password(user.password_hash, form.current_password.data) or step is None:
            flash("Current password or code is wrong.", "error")
        else:
            user.password_hash = hash_password(form.new_password.data)
            user.last_totp_step = step
            user.session_version += 1  # signs out every other session
            db.session.commit()
            logout_user()
            session.clear()
            flash("Password changed. Please sign in again.", "ok")
            return redirect(url_for("admin.login"))
    return render_template("admin/account.html", form=form, confirm=ConfirmForm())


@bp.post("/account/sign-out-everywhere")
@admin_required
def sign_out_everywhere():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    current_user.session_version += 1
    db.session.commit()
    logout_user()
    session.clear()
    return redirect(url_for("admin.login"))


# ---------- dashboard ----------

@bp.get("/")
@admin_required
def dashboard():
    counts = {
        "works": Work.query.count(),
        "clients": Client.query.count(),
        "reviews": Review.query.count(),
        "steps": ProcessStep.query.count(),
        "new_requests": BookingRequest.query.filter_by(status="new").count(),
    }
    latest = BookingRequest.query.order_by(BookingRequest.created_at.desc()).limit(5).all()
    return render_template("admin/dashboard.html", counts=counts, latest=latest, confirm=ConfirmForm())


@bp.post("/seed")
@admin_required
def seed():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    added = seed_starter_content()
    flash("Added sample " + ", ".join(added) + "." if added else "Nothing added: content already exists.", "ok")
    return redirect(url_for("admin.dashboard"))


# ---------- generic list / add / edit / delete ----------

class Section:
    def __init__(self, name, model, form_cls, title, singular, columns, order):
        self.name, self.model, self.form_cls = name, model, form_cls
        self.title, self.singular, self.columns, self.order = title, singular, columns, order


SECTIONS = {
    "works": Section("works", Work, WorkForm, "Works", "work",
                     [("title", "Title"), ("category", "Category"), ("client_name", "Client"), ("duration", "Length"),
                      ("sort_order", "Order"), ("is_published", "Shown")],
                     (Work.sort_order, Work.id)),
    "clients": Section("clients", Client, ClientForm, "Clients", "client",
                       [("name", "Name"), ("sort_order", "Order"), ("is_visible", "Shown")],
                       (Client.sort_order, Client.id)),
    "reviews": Section("reviews", Review, ReviewForm, "Reviews", "review",
                       [("author", "Name"), ("role", "Role"), ("quote", "Review"), ("sort_order", "Order"), ("is_visible", "Shown")],
                       (Review.sort_order, Review.id)),
    "steps": Section("steps", ProcessStep, ProcessStepForm, "Process steps", "step",
                     [("title", "Title"), ("icon", "Icon"), ("body", "Text"), ("sort_order", "Order")],
                     (ProcessStep.sort_order, ProcessStep.id)),
}


def _section(name):
    sec = SECTIONS.get(name)
    if not sec:
        abort(404)
    return sec


@bp.get("/<section>/")
@admin_required
def item_list(section):
    sec = _section(section)
    items = sec.model.query.order_by(*sec.order).all()
    return render_template("admin/list.html", sec=sec, items=items, confirm=ConfirmForm(), sections=SECTIONS)


@bp.route("/<section>/new", methods=["GET", "POST"])
@admin_required
def item_new(section):
    sec = _section(section)
    form = sec.form_cls()
    if request.method == "GET" and hasattr(form, "sort_order"):
        last = db.session.query(db.func.max(sec.model.sort_order)).scalar()
        form.sort_order.data = (last or 0) + 1
    if form.validate_on_submit():
        obj = sec.model()
        form.populate_obj(obj)
        _clean_obj(obj)
        db.session.add(obj)
        db.session.commit()
        flash(f"{sec.singular.title()} added.", "ok")
        return redirect(url_for("admin.item_list", section=section))
    return render_template("admin/form.html", sec=sec, form=form, obj=None)


@bp.route("/<section>/<int:item_id>/edit", methods=["GET", "POST"])
@admin_required
def item_edit(section, item_id):
    sec = _section(section)
    obj = db.session.get(sec.model, item_id) or abort(404)
    form = sec.form_cls(obj=obj)
    if form.validate_on_submit():
        form.populate_obj(obj)
        _clean_obj(obj)
        db.session.commit()
        flash(f"{sec.singular.title()} saved.", "ok")
        return redirect(url_for("admin.item_list", section=section))
    return render_template("admin/form.html", sec=sec, form=form, obj=obj, confirm=ConfirmForm())


@bp.post("/<section>/<int:item_id>/delete")
@admin_required
def item_delete(section, item_id):
    sec = _section(section)
    if not ConfirmForm().validate_on_submit():
        abort(400)
    obj = db.session.get(sec.model, item_id) or abort(404)
    db.session.delete(obj)
    db.session.commit()
    flash(f"{sec.singular.title()} deleted.", "ok")
    return redirect(url_for("admin.item_list", section=section))


def _clean_obj(obj):
    for col in obj.__table__.columns:
        val = getattr(obj, col.key, None)
        if isinstance(val, str):
            val = val.strip()
            setattr(obj, col.key, val if (val or not col.nullable) else None)
        if col.key == "sort_order" and val is None:
            obj.sort_order = 0


# ---------- page text ----------

@bp.route("/text", methods=["GET", "POST"])
@admin_required
def page_text():
    form = ConfirmForm()
    values = load_settings()
    errors = {}
    if request.method == "POST":
        if not form.validate_on_submit():
            abort(400)
        for spec in SETTINGS:
            raw = request.form.get(spec.key, "")
            val = raw.replace("\r\n", "\n").strip()
            if len(val) > 5000:
                errors[spec.key] = "Too long."
            elif spec.kind == "url" and val and not val.startswith("https://"):
                errors[spec.key] = "Use an https:// link."
            elif spec.kind == "number" and val and not val.isdigit():
                errors[spec.key] = "Whole number only."
            values[spec.key] = val
        if not errors:
            for spec in SETTINGS:
                save_setting(spec.key, values[spec.key])
            db.session.commit()
            flash("Page text saved.", "ok")
            return redirect(url_for("admin.page_text"))
        flash("Some fields need a fix.", "error")
    groups = {}
    for spec in SETTINGS:
        groups.setdefault(spec.section, []).append(spec)
    return render_template("admin/text.html", groups=groups, values=values, errors=errors, form=form)


@bp.post("/text/<key>/reset")
@admin_required
def text_reset(key):
    if not ConfirmForm().validate_on_submit() or key not in SETTINGS_BY_KEY:
        abort(400)
    save_setting(key, SETTINGS_BY_KEY[key].default)
    db.session.commit()
    flash("Restored the original text.", "ok")
    return redirect(url_for("admin.page_text") + f"#f-{key}")


# ---------- booking requests ----------

@bp.get("/requests/")
@admin_required
def requests_list():
    status = request.args.get("status")
    q = BookingRequest.query
    if status in BookingRequest.STATUSES:
        q = q.filter_by(status=status)
    items = q.order_by(BookingRequest.created_at.desc()).limit(500).all()
    return render_template("admin/requests.html", items=items, status=status, statuses=BookingRequest.STATUSES)


@bp.route("/requests/<int:item_id>", methods=["GET", "POST"])
@admin_required
def request_view(item_id):
    item = db.session.get(BookingRequest, item_id) or abort(404)
    form = RequestForm(obj=item)
    if form.validate_on_submit():
        item.status = form.status.data
        item.notes = (form.notes.data or "").strip() or None
        db.session.commit()
        flash("Request updated.", "ok")
        return redirect(url_for("admin.request_view", item_id=item.id))
    return render_template("admin/request.html", item=item, form=form, confirm=ConfirmForm())


@bp.post("/requests/<int:item_id>/delete")
@admin_required
def request_delete(item_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    item = db.session.get(BookingRequest, item_id) or abort(404)
    db.session.delete(item)
    db.session.commit()
    flash("Request deleted.", "ok")
    return redirect(url_for("admin.requests_list"))
