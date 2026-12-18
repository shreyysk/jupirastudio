"""Booking requests inbox, visitor stats and the email test button."""
import csv
import io
import os
from datetime import date
from urllib.parse import quote

from flask import Response, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from sqlalchemy import or_

from .. import analytics
from ..content import load_settings
from ..extensions import db
from ..mailer import alert_recipients, mail_configured, send_mail
from ..models import BookingAttachment, BookingRequest, utcnow
from ..storage import UploadError, get_storage
from . import bp
from .forms import ConfirmForm, RequestForm
from .routes import admin_required


@bp.app_context_processor
def unread_requests():
    if request.blueprint != "admin" or not current_user.is_authenticated:
        return {}
    return {"unread_requests": BookingRequest.query.filter(BookingRequest.read_at.is_(None)).count()}


def _filtered():
    q = BookingRequest.query
    status = request.args.get("status")
    if status in BookingRequest.STATUSES:
        q = q.filter_by(status=status)
    else:
        status = None
    view = request.args.get("view")
    if view == "unread":
        q = q.filter(BookingRequest.read_at.is_(None))
    elif view == "follow":
        q = q.filter(BookingRequest.follow_up_on.isnot(None), BookingRequest.follow_up_on <= date.today(),
                     BookingRequest.status.notin_(["won", "closed"]))
    else:
        view = None
    text = (request.args.get("q") or "").strip()[:100]
    if text:
        like = f"%{text}%"
        q = q.filter(or_(BookingRequest.name.ilike(like), BookingRequest.email.ilike(like),
                         BookingRequest.whatsapp.ilike(like), BookingRequest.plan.ilike(like),
                         BookingRequest.notes.ilike(like), BookingRequest.video_type.ilike(like)))
    return q, status, view, text


def wa_link(number, text=""):
    digits = "".join(ch for ch in (number or "") if ch.isdigit())
    if not digits:
        return None
    return f"https://wa.me/{digits}" + (f"?text={quote(text)}" if text else "")


def reply_links(item):
    first = item.name.split()[0] if item.name else ""
    hello = f"Hi {first}, thanks for your {item.video_type.lower()} request at Jupira Studio. "
    mail = None
    if item.email:
        mail = f"mailto:{item.email}?subject={quote('Your project with Jupira Studio')}&body={quote(hello)}"
    return {"email": mail, "whatsapp": wa_link(item.whatsapp, hello)}


@bp.get("/requests/")
@admin_required
def requests_list():
    q, status, view, text = _filtered()
    items = q.order_by(BookingRequest.created_at.desc()).limit(500).all()
    due = (BookingRequest.query.filter(BookingRequest.follow_up_on.isnot(None), BookingRequest.follow_up_on <= date.today(),
                                       BookingRequest.status.notin_(["won", "closed"])).count())
    return render_template("admin/requests.html", items=items, status=status, view=view, text=text, due=due,
                           statuses=BookingRequest.STATUSES, confirm=ConfirmForm(), today=date.today())


@bp.get("/requests/export.csv")
@admin_required
def requests_export():
    q, _status, _view, _text = _filtered()
    out = io.StringIO()
    w = csv.writer(out)
    cols = ["created_at", "status", "name", "email", "whatsapp", "contact_via", "video_type", "length", "deadline",
            "currency", "budget", "plan", "reference_links", "attachment_names", "source", "follow_up_on", "notes"]
    w.writerow(cols)

    def cell(v):
        v = "" if v is None else str(v)
        # Stop spreadsheet apps from running a visitor's text as a formula.
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v

    for r in q.order_by(BookingRequest.created_at.desc()).all():
        w.writerow([cell(getattr(r, c)) for c in cols])
    name = f"jupira-requests-{date.today().isoformat()}.csv"
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.post("/requests/<int:item_id>/status")
@admin_required
def request_status(item_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    item = db.session.get(BookingRequest, item_id) or abort(404)
    status = request.form.get("status")
    if status not in BookingRequest.STATUSES:
        abort(400)
    item.status = status
    item.read_at = item.read_at or utcnow()
    db.session.commit()
    nxt = request.form.get("next") or ""
    if nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(url_for("admin.requests_list"))


@bp.route("/requests/<int:item_id>", methods=["GET", "POST"])
@admin_required
def request_view(item_id):
    item = db.session.get(BookingRequest, item_id) or abort(404)
    if item.read_at is None:
        item.read_at = utcnow()
        db.session.commit()
    form = RequestForm(obj=item)
    if form.validate_on_submit():
        item.status = form.status.data
        item.notes = (form.notes.data or "").strip() or None
        item.follow_up_on = form.follow_up_on.data
        db.session.commit()
        flash("Request updated.", "ok")
        return redirect(url_for("admin.request_view", item_id=item.id))
    newer = (BookingRequest.query.filter(BookingRequest.id > item.id).order_by(BookingRequest.id.asc()).first())
    older = (BookingRequest.query.filter(BookingRequest.id < item.id).order_by(BookingRequest.id.desc()).first())
    return render_template("admin/request.html", item=item, form=form, confirm=ConfirmForm(), links=reply_links(item),
                           newer=newer, older=older)


@bp.post("/requests/<int:item_id>/unread")
@admin_required
def request_unread(item_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    item = db.session.get(BookingRequest, item_id) or abort(404)
    item.read_at = None
    db.session.commit()
    flash("Marked as unread.", "ok")
    return redirect(url_for("admin.requests_list"))


@bp.get("/requests/<int:item_id>/files/<int:file_id>")
@admin_required
def request_file(item_id, file_id):
    att = db.session.get(BookingAttachment, file_id)
    if att is None or att.request_id != item_id:
        abort(404)
    try:
        path = get_storage().path(att.key)
    except UploadError:
        abort(404)
    if not os.path.isfile(path):
        abort(404)
    # Always a download: these came from strangers, never show them inside the admin.
    return send_file(path, mimetype=att.content_type, as_attachment=True, download_name=att.original_name,
                     max_age=0)


def delete_request(item):
    store = get_storage()
    for att in list(item.attachments):
        store.delete(att.key)
    db.session.delete(item)


@bp.post("/requests/<int:item_id>/delete")
@admin_required
def request_delete(item_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    item = db.session.get(BookingRequest, item_id) or abort(404)
    delete_request(item)
    db.session.commit()
    flash("Request deleted, with its files.", "ok")
    return redirect(url_for("admin.requests_list"))


# ---------- email ----------

@bp.post("/email-test")
@admin_required
def email_test():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    to = alert_recipients(load_settings())
    if not mail_configured():
        flash("Email is not set up on the server yet (MAIL_SERVER and MAIL_FROM). See the README.", "error")
    elif not to:
        flash("No one to send to. Add an email under Page text > Search & sharing.", "error")
    else:
        try:
            send_mail(to, "Test email from your Jupira Studio website",
                      "It works. New booking requests will arrive like this.", wait=True)
            flash("Test email sent to " + ", ".join(to) + ".", "ok")
        except Exception as e:  # noqa: BLE001 - show the admin what went wrong
            current_app.logger.exception("Test email failed")
            flash(f"Could not send: {type(e).__name__}: {str(e)[:200]}", "error")
    return redirect(url_for("admin.account"))


# ---------- visitor stats ----------

@bp.get("/stats")
@admin_required
def stats():
    days = request.args.get("days", 30, type=int)
    if days not in (7, 30, 90, 365):
        days = 30
    return render_template("admin/stats.html", r=analytics.report(days), enabled=analytics.enabled(),
                           keep_days=current_app.config["ANALYTICS_KEEP_DAYS"])


@bp.post("/stats/clear")
@admin_required
def stats_clear():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    from ..models import PageView, SiteEvent

    PageView.query.delete()
    SiteEvent.query.delete()
    db.session.commit()
    flash("Visitor stats cleared.", "ok")
    return redirect(url_for("admin.stats"))


def follow_ups_due():
    return (BookingRequest.query.filter(BookingRequest.follow_up_on.isnot(None),
                                        BookingRequest.follow_up_on <= date.today(),
                                        BookingRequest.status.notin_(["won", "closed"]))
            .order_by(BookingRequest.follow_up_on).limit(10).all())
