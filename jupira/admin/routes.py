"""Hidden admin dashboard. Mounted under ADMIN_URL_PREFIX; nothing links here."""
from functools import wraps

from flask import (abort, current_app, flash, jsonify, redirect, render_template, request, send_from_directory, session,
                   url_for)
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf

from email_validator import EmailNotValidError, validate_email

from .. import optimize
from ..accounts import touch_device
from ..content import SETTINGS, SETTINGS_BY_KEY, Setting, lines, load_settings, save_setting
from ..extensions import db
from ..media import (ADVICE, KIND_MAX_MB, delete_media, finish_direct, in_use, max_mb, save_upload, start_direct,
                     storage_status, usage, usage_map)
from ..models import CATEGORIES, MEDIA_SLOTS, BookingRequest, Client, MediaFile, ProcessStep, Review, VideoJob, Work
from ..site import CONTENT_MODELS
from ..storage import UploadError, get_storage
from ..text import slugify
from . import bp
from .forms import ConfirmForm, MediaEditForm, MediaUploadForm, ReviewForm, WorkForm


@bp.before_request
def keep_session_short():
    # Every admin request refreshes the 30-minute (configurable) idle timeout.
    session.permanent = True
    if current_user.is_authenticated:
        touch_device()


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        return view(*args, **kwargs)

    return wrapper


# ---------- dashboard ----------

@bp.get("/")
@admin_required
def dashboard():
    counts = {
        "works": Work.query.count(),
        "reviews": Review.query.count(),
        "new_requests": BookingRequest.query.filter_by(status="new").count(),
    }
    latest = BookingRequest.query.order_by(BookingRequest.created_at.desc()).limit(5).all()
    from .leads import follow_ups_due

    return render_template("admin/dashboard.html", counts=counts, latest=latest, follow_ups=follow_ups_due())


# ---------- generic list / add / edit / delete ----------

class Section:
    def __init__(self, name, model, form_cls, title, singular, columns, order, visible_field=None):
        self.name, self.model, self.form_cls = name, model, form_cls
        self.title, self.singular, self.columns, self.order = title, singular, columns, order
        self.visible_field = visible_field
        self.media = MEDIA_SLOTS.get(name, [])
        self.media_fields = {f"{slot}_url" for slot, _k, _l in self.media}


SECTIONS = {
    "works": Section("works", Work, WorkForm, "Work", "work",
                     [("title", "Title"), ("category", "Category"), ("client_name", "Client"), ("duration", "Length"),
                      ("is_published", "Shown")],
                     (Work.sort_order, Work.id), "is_published"),
    "reviews": Section("reviews", Review, ReviewForm, "Reviews", "review",
                       [("author", "Name"), ("role", "Role"), ("quote", "Review"), ("is_visible", "Shown")],
                       (Review.sort_order, Review.id), "is_visible"),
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
    q = sec.model.query
    category = request.args.get("category")
    if sec.model is Work and category in CATEGORIES:
        q = q.filter_by(category=category)
    else:
        category = None
    items = q.order_by(*sec.order).all()
    thumbs = {it.id: _thumb(sec, it) for it in items} if sec.media else {}
    return render_template("admin/list.html", sec=sec, items=items, category=category, categories=CATEGORIES,
                           thumbs=thumbs, making=_making(items) if section == "works" else {})


def _making(works):
    """{work id: (file id, state, sentence)} for works whose video is not light yet."""
    notes = optimize.notes()
    if not notes:
        return {}
    ids = dict(db.session.query(MediaFile.key, MediaFile.id).filter(MediaFile.key.in_(notes)))
    return {w.id: (ids[k], *notes[k]) for w in works for k in (w.preview_key, w.video_key) if k in notes}


def _thumb(sec, obj):
    """A small picture for list rows: the first image slot that has something."""
    from ..storage import media_url
    for slot, kind, _label in sec.media:
        if kind == "image":
            url = media_url(getattr(obj, f"{slot}_url"), getattr(obj, f"{slot}_key"))
            if url:
                return url
    return None


@bp.post("/<section>/reorder")
@admin_required
def item_reorder(section):
    """Save a new order from drag and drop. Body: {"ids": [3, 1, 2]} (may be a filtered subset)."""
    sec = _section(section)
    ids = (request.get_json(silent=True) or {}).get("ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids) or len(set(ids)) != len(ids):
        return jsonify(ok=False, error="Bad order"), 400
    items = sec.model.query.order_by(*sec.order).all()
    by_id = {it.id: it for it in items}
    if any(i not in by_id for i in ids):
        return jsonify(ok=False, error="Unknown item"), 400
    # Put the moved items back into the same slots they occupied, in the new order,
    # so reordering a filtered list leaves everything else where it was.
    wanted = set(ids)
    slots = [n for n, it in enumerate(items) if it.id in wanted]
    for n, item_id in zip(slots, ids):
        items[n] = by_id[item_id]
    for n, it in enumerate(items):
        it.sort_order = n
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/<section>/<int:item_id>/toggle")
@admin_required
def item_toggle(section, item_id):
    sec = _section(section)
    if not sec.visible_field:
        abort(404)
    obj = db.session.get(sec.model, item_id) or abort(404)
    setattr(obj, sec.visible_field, not getattr(obj, sec.visible_field))
    db.session.commit()
    if request.is_json or request.accept_mimetypes.best == "application/json":
        return jsonify(ok=True, visible=getattr(obj, sec.visible_field))
    return redirect(request.referrer or url_for("admin.item_list", section=section))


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
        if hasattr(obj, "sort_order") and request.form.get("place") == "top":
            first = db.session.query(db.func.min(sec.model.sort_order)).scalar()
            obj.sort_order = (first or 0) - 1
        try:
            _apply_media(sec, obj)
        except UploadError as e:
            db.session.rollback()
            flash(str(e), "error")
        else:
            db.session.add(obj)
            db.session.commit()
            flash(f"{sec.singular.title()} added.", "ok")
            return redirect(url_for("admin.item_list", section=section))
    return _render_form(sec, form, None)


@bp.route("/<section>/<int:item_id>/edit", methods=["GET", "POST"])
@admin_required
def item_edit(section, item_id):
    sec = _section(section)
    obj = db.session.get(sec.model, item_id) or abort(404)
    form = sec.form_cls(obj=obj)
    if form.validate_on_submit():
        form.populate_obj(obj)
        _clean_obj(obj)
        try:
            _apply_media(sec, obj)
        except UploadError as e:
            db.session.rollback()
            obj = db.session.get(sec.model, item_id)
            flash(str(e), "error")
        else:
            db.session.commit()
            flash(f"{sec.singular.title()} saved.", "ok")
            return redirect(url_for("admin.item_list", section=section))
    return _render_form(sec, form, obj)


def _render_form(sec, form, obj):
    from ..storage import media_url
    library = {}
    current = {}
    for slot, kind, _label in sec.media:
        if kind not in library:
            library[kind] = MediaFile.query.filter_by(kind=kind).order_by(MediaFile.created_at.desc()).all()
        if obj is not None:
            key = getattr(obj, f"{slot}_key")
            mf = MediaFile.query.filter_by(key=key).first() if key else None
            current[slot] = {"url": media_url(getattr(obj, f"{slot}_url"), key), "file": mf}
    return render_template("admin/form.html", sec=sec, form=form, obj=obj, library=library, current=current,
                           rules=upload_rules() if sec.media else None, making=optimize.notes() if sec.name == "works" else {})


def _apply_media(sec, obj):
    """Handle each media slot: a new upload, a pick from Files, removal, or a pasted link."""
    film = getattr(obj, "video_key", None)
    for slot, kind, _label in sec.media:
        key_attr, url_attr = f"{slot}_key", f"{slot}_url"
        upload = request.files.get(f"{slot}_file")
        pick = request.form.get(f"{slot}_pick", "")
        if upload and upload.filename:
            mf = save_upload(upload, expect_kind=kind)
            setattr(obj, key_attr, mf.key)
            setattr(obj, url_attr, None)
        elif pick == "__none__":
            setattr(obj, key_attr, None)
            setattr(obj, url_attr, None)
        elif pick.isdigit():
            mf = db.session.get(MediaFile, int(pick))
            if mf is None or mf.kind != kind:
                raise UploadError("That file is not available any more.")
            setattr(obj, key_attr, mf.key)
            setattr(obj, url_attr, None)
        elif getattr(obj, url_attr):
            # A pasted link replaces an uploaded file in this slot.
            setattr(obj, key_attr, None)
    if sec.model is Work and obj.video_key and obj.video_key != film:
        # A film that was made light earlier brings its loop and cover along.
        with db.session.no_autoflush:
            mf = MediaFile.query.filter_by(key=obj.video_key).first()
            if mf:
                optimize.fill(obj, mf)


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


def _ensure_slug(obj):
    if not isinstance(obj, Work):
        return
    base = obj.slug or slugify(obj.title)
    slug, n = base, 2
    with db.session.no_autoflush:
        while Work.query.filter(Work.slug == slug, Work.id != obj.id).first() is not None:
            slug = f"{base}-{n}"
            n += 1
    obj.slug = slug


def _clean_obj(obj):
    for col in obj.__table__.columns:
        val = getattr(obj, col.key, None)
        if isinstance(val, str):
            val = val.strip()
            setattr(obj, col.key, val if (val or not col.nullable) else None)
        if col.key == "sort_order" and val is None:
            obj.sort_order = 0
    _ensure_slug(obj)


# ---------- page text ----------

def _page_specs(page):
    """What one of the two text pages edits: saved settings, plus the client names and process steps on Page text.
    Returns (specs, values, rows), where rows maps a field to the (step, column) it belongs to."""
    settings, rows = load_settings(), {}
    specs = [s for s in SETTINGS if s.page == page]
    values = {s.key: settings[s.key] for s in specs}
    if page != "text":
        return specs, values, rows

    def after(section, extra):
        at = max(i for i, s in enumerate(specs) if s.section == section) + 1
        specs[at:at] = extra

    steps = []
    for n, st in enumerate(ProcessStep.query.order_by(ProcessStep.sort_order, ProcessStep.id), 1):
        for col, label, kind in (("title", "name", "text"), ("body", "text", "textarea"),
                                 ("more", "extra text (shown on hover)", "textarea")):
            spec = Setting(f"step_{st.id}_{col}", f"Step {n}: {label}", "", kind=kind, section="Process", group="row")
            steps.append(spec)
            values[spec.key], rows[spec.key] = getattr(st, col), (st, col)
    after("Process", steps)
    names = Client.query.filter_by(is_visible=True).order_by(Client.sort_order, Client.id).all()
    after("Clients", [Setting("client_names", "Client names (one per line)", "", kind="lines", section="Clients",
                              group="row", help="Shown in the moving strip, in this order.")])
    values["client_names"] = "\n".join(c.name for c in names)
    return specs, values, rows


def _save_client_names(names):
    """Show exactly these clients, in this order. A name that is taken out is hidden, so its logo is not lost."""
    left = Client.query.order_by(Client.is_visible.desc(), Client.sort_order, Client.id).all()
    ordered = []
    for name in names:
        client = next((c for c in left if c.name == name), None)
        if client:
            left.remove(client)
        else:
            client = Client(name=name)
            db.session.add(client)
        client.is_visible = True
        ordered.append(client)
    for client in left:
        client.is_visible = False
    for n, client in enumerate(ordered + left):
        client.sort_order = n


def _field_error(spec, val, rows):
    if len(val) > 5000:
        return "Too long."
    if spec.kind == "url" and val and not val.startswith("https://"):
        return "Use an https:// link."
    if spec.kind == "email" and val and not _valid_email(val):
        return "That does not look like an email address."
    if spec.key == "alert_emails":
        bad = [e for e in lines(val) if not _valid_email(e)]
        if bad:
            return "Not an email: " + ", ".join(bad[:3])
    if spec.key == "client_names" and any(len(n) > 120 for n in lines(val)):
        return "A name can be up to 120 characters."
    if spec.key in rows and rows[spec.key][1] == "title" and not 0 < len(val) <= 80:
        return "A step needs a name of up to 80 characters."
    return None


@bp.route("/text", methods=["GET", "POST"], endpoint="page_text", defaults={"page": "text"})
@bp.route("/contact", methods=["GET", "POST"], endpoint="contact", defaults={"page": "contact"})
@admin_required
def text_page(page):
    title = {"text": "Page text", "contact": "Contact details"}[page]
    form = ConfirmForm()
    specs, values, rows = _page_specs(page)
    before, errors = dict(values), {}
    if request.method == "POST":
        if not form.validate_on_submit():
            abort(400)
        for spec in specs:
            # A field the form did not send keeps its text (a step added while the page was open).
            val = request.form.get(spec.key, before[spec.key]).replace("\r\n", "\n").strip()
            error = _field_error(spec, val, rows)
            if error:
                errors[spec.key] = error
            values[spec.key] = val
        if not errors:
            for spec in specs:
                if spec.group != "row":
                    save_setting(spec.key, values[spec.key])
            for key, (step, col) in rows.items():
                setattr(step, col, values[key])
            if page == "text" and lines(values["client_names"]) != lines(before["client_names"]):
                _save_client_names(lines(values["client_names"]))
            db.session.commit()
            flash(f"{title} saved.", "ok")
            return redirect(request.path)
        flash("Some fields need a fix.", "error")
    groups = {}
    for spec in specs:
        groups.setdefault(spec.section, []).append(spec)
    return render_template("admin/text.html", title=title, page=page, groups=groups, values=values, errors=errors, form=form)


@bp.post("/text/<key>/reset")
@admin_required
def text_reset(key):
    if not ConfirmForm().validate_on_submit() or key not in SETTINGS_BY_KEY:
        abort(400)
    spec = SETTINGS_BY_KEY[key]
    save_setting(key, spec.default)
    db.session.commit()
    flash("Restored the original text.", "ok")
    return redirect(url_for("admin.contact" if spec.page == "contact" else "admin.page_text") + f"#f-{key}")


def _valid_email(value):
    try:
        validate_email(value, check_deliverability=False)
        return True
    except EmailNotValidError:
        return False


# ---------- files (uploaded media library) ----------

@bp.route("/files/", methods=["GET", "POST"])
@admin_required
def files():
    form = MediaUploadForm()
    if form.validate_on_submit():
        uploads = [f for f in request.files.getlist("files") if f and f.filename]
        if not uploads:
            flash("Choose at least one file.", "error")
        else:
            done, failed = 0, []
            for f in uploads:
                try:
                    save_upload(f, title=form.title.data.strip() if len(uploads) == 1 and form.title.data else None)
                    db.session.commit()
                    done += 1
                except UploadError as e:
                    db.session.rollback()
                    failed.append(str(e))
            if done:
                flash(f"Uploaded {done} file{'s' if done != 1 else ''}.", "ok")
            for msg in failed:
                flash(msg, "error")
            return redirect(url_for("admin.files", kind=request.args.get("kind")))
    kind = request.args.get("kind")
    q = MediaFile.query
    if kind in {"video", "image", "document"}:
        q = q.filter_by(kind=kind)
    elif kind != "unused":
        kind = None
    biggest = request.args.get("sort") == "size"
    items = q.order_by(*([MediaFile.size_bytes.desc()] if biggest else []), MediaFile.created_at.desc()).all()
    if kind == "unused":
        keep = in_use()
        items = [m for m in items if m.key not in keep]
    n = request.args.get("uploaded", type=int)
    if n:
        flash(f"Uploaded {n} file{'s' if n != 1 else ''}.", "ok")
        return redirect(url_for("admin.files"))
    return render_template("admin/files.html", items=items, kind=kind, biggest=biggest, used=usage_map(),
                           store=get_storage(), form=form, storage=storage_status(), rules=upload_rules())


def upload_rules():
    """What the upload box in the browser needs to check files before sending them."""
    from ..storage import ALLOWED
    return {"max": {k: max_mb(k) for k in ALLOWED}, "types": {k: list(t) for k, t in ALLOWED.items()}, "advice": ADVICE,
            "left": storage_status()["left"],
            "convert": current_app.config["MAX_ORIGINAL_MB"] if optimize.enabled() else 0, "start": url_for("admin.upload_start"), "send": url_for("admin.upload_send"),
            "finish": url_for("admin.upload_finish"), "ping": url_for("admin.upload_ping"),
            "guide": url_for("admin.file_guide")}


def _upload_answer(work, place=""):
    """Run one upload step; answer with the saved file, or a message that can be shown as it is."""
    try:
        mf = work()
        db.session.commit()
    except UploadError as e:
        db.session.rollback()
        return jsonify(ok=False, error=str(e)), 400
    optimize.start(mf, str(place or ""))
    return jsonify(ok=True, id=mf.id, label=mf.label, kind=mf.kind)


@bp.post("/files/upload/start")
@admin_required
def upload_start():
    """First step: check the file, and hand out a link straight to the bucket when there is one."""
    data = request.get_json(silent=True) or {}
    name, size, kind = data.get("name"), data.get("size"), data.get("kind") or None
    if not isinstance(name, str) or not isinstance(size, int):
        return jsonify(ok=False, error="Bad request"), 400
    try:
        return jsonify(ok=True, direct=start_direct(name, size, kind))
    except UploadError as e:
        return jsonify(ok=False, error=str(e)), 400


@bp.post("/files/upload/finish")
@admin_required
def upload_finish():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()[:200]
    return _upload_answer(lambda: finish_direct(data.get("ticket"), title), data.get("place"))


@bp.post("/files/upload/send")
@admin_required
def upload_send():
    """One file through this app: images always, and everything when the bucket can't be reached directly."""
    title = request.form.get("title", "").strip()[:200]
    return _upload_answer(lambda: save_upload(request.files.get("file"), expect_kind=request.form.get("kind") or None,
                                              title=title), request.form.get("place"))


@bp.post("/files/upload/ping")
@admin_required
def upload_ping():
    """Keeps the sign-in (and a sleeping free server) alive during a long upload."""
    return jsonify(ok=True, csrf=generate_csrf())


@bp.get("/files/guide")
@admin_required
def file_guide():
    return render_template("admin/guide.html", storage=storage_status(), kind_max=KIND_MAX_MB, advice=ADVICE,
                           max_mb=current_app.config["MAX_UPLOAD_MB"], direct=get_storage().upload_origin(),
                           here=request.host_url.rstrip("/"), convert=optimize.enabled(),
                           original_mb=current_app.config["MAX_ORIGINAL_MB"])


@bp.get("/files/guide/handbrake-presets")
@admin_required
def handbrake_presets():
    return send_from_directory(current_app.root_path + "/guide_files", "jupira-handbrake.json", as_attachment=True)


def _live_keys():
    """Files the published site shows right now."""
    from ..site import live_snapshot, published_version
    if published_version() is None:
        return set()
    snap = live_snapshot()
    return {v for part in ("works", "clients", "reviews") for item in snap.get(part, [])
            for k, v in item.items() if k.endswith("_key") and v}


@bp.route("/files/<int:file_id>", methods=["GET", "POST"])
@admin_required
def file_view(file_id):
    mf = db.session.get(MediaFile, file_id) or abort(404)
    form = MediaEditForm(obj=mf)
    if form.validate_on_submit():
        mf.title = (form.title.data or "").strip() or None
        db.session.commit()
        flash("File saved.", "ok")
        return redirect(url_for("admin.file_view", file_id=mf.id))
    job = VideoJob.query.filter_by(media_id=mf.id).first()
    return render_template("admin/file.html", mf=mf, form=form, used=usage(mf.key), url=get_storage().url(mf.key),
                           live=mf.key in _live_keys(), rules=upload_rules(), light=optimize.describe(job) if job else None,
                           can_convert=optimize.enabled() and mf.kind == "video", place=_place(mf))


def _place(mf):
    """The slot a video is used in, so that a new version of a loop is made into a loop again."""
    loop = Work.query.filter_by(preview_key=mf.key).first() and not Work.query.filter_by(video_key=mf.key).first()
    return "preview" if loop else ""


@bp.route("/files/<int:file_id>/light", methods=["GET", "POST"])
@admin_required
def file_light(file_id):
    """How far the light version is; or, sent as a form, make it (again)."""
    mf = db.session.get(MediaFile, file_id) or abort(404)
    if request.method == "GET":
        job = VideoJob.query.filter_by(media_id=mf.id).first() or abort(404)
        now, text = optimize.describe(job)
        return jsonify(ok=True, state=now, text=text)
    if not ConfirmForm().validate_on_submit():
        abort(400)
    job = optimize.start(mf, _place(mf), again=True)
    if job:
        now, text = optimize.describe(job)
        flash(text, "error" if now == "failed" else "ok")
    return redirect(url_for("admin.file_view", file_id=mf.id))


@bp.get("/files/<int:file_id>/play")
@admin_required
def file_play(file_id):
    """The video for the cover picker."""
    mf = db.session.get(MediaFile, file_id) or abort(404)
    if mf.kind != "video":
        abort(404)
    return get_storage().play(mf.key, mf.content_type, direct=request.args.get("direct") == "1")


@bp.post("/files/<int:file_id>/replace")
@admin_required
def file_replace(file_id):
    """Upload a new version: everything that used the old file now uses the new one."""
    if not ConfirmForm().validate_on_submit():
        abort(400)
    mf = db.session.get(MediaFile, file_id) or abort(404)
    sent = request.form.get("uploaded_id", type=int)  # already uploaded by the upload box
    try:
        if sent:
            new = db.session.get(MediaFile, sent)
            if new is None or new.id == mf.id or new.kind != mf.kind:
                raise UploadError("That upload is not available any more. Please try again.")
            new.title = mf.title
        else:
            new = save_upload(request.files.get("file"), expect_kind=mf.kind, title=mf.title)
    except UploadError as e:
        db.session.rollback()
        flash(str(e), "error")
        return redirect(url_for("admin.file_view", file_id=mf.id))
    old_key = mf.key
    for section, item_id, _label in usage(old_key):
        obj = db.session.get(CONTENT_MODELS[section], item_id)
        for slot, _kind, _l in MEDIA_SLOTS[section]:
            if getattr(obj, f"{slot}_key") == old_key:
                setattr(obj, f"{slot}_key", new.key)
    if old_key in _live_keys():
        # Visitors still see the old file until the next publish, so it stays for now.
        mf.title = f"Old version · {mf.label}"[:200]
        flash("File replaced in your draft. Publish to put it live. The old version is kept until then; "
              "delete it later under Files › Not used.", "ok")
    else:
        delete_media(mf)
        flash("File replaced everywhere it was used.", "ok")
    db.session.commit()
    return redirect(url_for("admin.file_view", file_id=new.id))


@bp.post("/files/<int:file_id>/delete")
@admin_required
def file_delete(file_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    mf = db.session.get(MediaFile, file_id) or abort(404)
    used = usage(mf.key)
    if not used and mf.key in _live_keys() and request.form.get("force") != "1":
        flash("The live site still shows this file. Publish your changes first, then delete it.", "error")
        return redirect(url_for("admin.file_view", file_id=mf.id))
    if used and request.form.get("force") != "1":
        flash("This file is still used by: " + ", ".join(label for _s, _i, label in used)
              + ". Remove it there first, or use “Delete anyway”.", "error")
        return redirect(url_for("admin.file_view", file_id=mf.id))
    for section, item_id, _label in used:
        obj = db.session.get(CONTENT_MODELS[section], item_id)
        for slot, _kind, _l in MEDIA_SLOTS[section]:
            if getattr(obj, f"{slot}_key") == mf.key:
                setattr(obj, f"{slot}_key", None)
    delete_media(mf)
    db.session.commit()
    flash("File deleted.", "ok")
    return redirect(url_for("admin.files"))
