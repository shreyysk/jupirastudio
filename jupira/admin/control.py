"""Control pack: section layout, live preview, draft/publish, version history, backup/restore."""
import io
import json
import zipfile
from datetime import date, datetime, timezone

from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from ..deploy import start_site_update
from ..extensions import db
from ..media import check_room
from ..models import BookingAttachment, BookingRequest, MediaFile, SiteVersion
from ..public.routes import home_context
from ..security import CSP
from ..site import (SECTIONS, build_snapshot, has_unpublished_changes, load_layout, publish, publish_existing,
                    published_version, restore_into_draft, save_layout, validate_snapshot)
from ..storage import UploadError, get_storage, make_variants
from . import bp
from .forms import ConfirmForm
from .routes import admin_required


@bp.app_context_processor
def admin_status():
    # Only computed on admin pages for a signed-in admin.
    if not request.blueprint == "admin" or not current_user.is_authenticated:
        return {}
    return {"unpublished": has_unpublished_changes()}


def _safe_next(default):
    nxt = request.form.get("next") or ""
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else default


def _check_csrf():
    if not ConfirmForm().validate_on_submit():
        abort(400)


def _frameable(resp):
    resp.headers["Content-Security-Policy"] = CSP.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    return resp


# ---------- layout ----------

@bp.route("/layout", methods=["GET", "POST"])
@admin_required
def layout():
    if request.method == "POST":
        _check_csrf()
        save_layout(request.form.getlist("order"), request.form.getlist("hidden"))
        db.session.commit()
        flash("Section order saved. Publish to put it live.", "ok")
        return redirect(url_for("admin.layout"))
    return render_template("admin/layout.html", layout=load_layout(), sections=dict(SECTIONS))


# ---------- preview ----------

@bp.get("/preview")
@admin_required
def preview():
    version = None
    vid = request.args.get("version", type=int)
    if vid:
        version = db.session.get(SiteVersion, vid) or abort(404)
    return render_template("admin/preview.html", version=version)


@bp.get("/preview/site")
@admin_required
def preview_site():
    vid = request.args.get("version", type=int)
    if vid:
        v = db.session.get(SiteVersion, vid) or abort(404)
        snap = json.loads(v.data)
    else:
        snap = build_snapshot()
    resp = current_app.make_response(render_template("public/index.html", **home_context(snap, preview=True)))
    return _frameable(resp)


# ---------- publish & versions ----------

def _flash_live(text, here=""):
    """Say what was published and, when the public site is a separate copy, start its update."""
    if not current_app.config["PUBLIC_API_URL"]:
        return flash(text + here, "ok")
    started, told = start_site_update()
    flash(f"{text} {told}", "ok" if started or not current_app.config["GITHUB_PUBLISH_KEY"] else "error")


@bp.post("/publish")
@admin_required
def publish_now():
    _check_csrf()
    v = publish(request.form.get("note", ""), user=current_user)
    _flash_live(f"Published version {v.id}.", " It is now live.")
    return redirect(_safe_next(url_for("admin.versions")))


@bp.post("/update-public-site")
@admin_required
def update_public_site():
    """Copy the live version to the public site again: a new release changes its look without changing the content."""
    _check_csrf()
    started, told = start_site_update()
    flash(told, "ok" if started else "error")
    return redirect(_safe_next(url_for("admin.dashboard")))


@bp.get("/versions")
@admin_required
def versions():
    items = SiteVersion.query.order_by(SiteVersion.id.desc()).limit(200).all()
    return render_template("admin/versions.html", items=items, live=published_version())


@bp.post("/versions/<int:vid>/restore")
@admin_required
def version_restore(vid):
    _check_csrf()
    v = db.session.get(SiteVersion, vid) or abort(404)
    restore_into_draft(json.loads(v.data))
    flash(f"Version {v.id} copied into the draft. Check the preview, then publish.", "ok")
    return redirect(url_for("admin.preview"))


@bp.post("/versions/<int:vid>/publish")
@admin_required
def version_publish(vid):
    _check_csrf()
    v = db.session.get(SiteVersion, vid) or abort(404)
    new = publish_existing(v, user=current_user)
    _flash_live(f"Version {v.id} is published again (saved as version {new.id}). Your draft was not changed.")
    return redirect(url_for("admin.versions"))


@bp.post("/versions/<int:vid>/delete")
@admin_required
def version_delete(vid):
    _check_csrf()
    v = db.session.get(SiteVersion, vid) or abort(404)
    if v.is_published:
        flash("The live version cannot be deleted.", "error")
    else:
        db.session.delete(v)
        db.session.commit()
        flash(f"Version {vid} deleted.", "ok")
    return redirect(url_for("admin.versions"))


@bp.post("/discard-draft")
@admin_required
def discard_draft():
    _check_csrf()
    v = published_version()
    if v is None:
        flash("Nothing is published yet, so there is nothing to go back to.", "error")
    else:
        restore_into_draft(json.loads(v.data))
        flash("Draft changes thrown away. The draft matches the live site again.", "ok")
    return redirect(_safe_next(url_for("admin.dashboard")))


# ---------- backup & restore ----------

BACKUP_FORMAT = 1


def _req_dict(r):
    out = {}
    for c in r.__table__.columns:
        v = getattr(r, c.key)
        out[c.key] = v.isoformat() if isinstance(v, (datetime, date)) else v
    return out


@bp.get("/backup")
@admin_required
def backup():
    files = MediaFile.query.all()
    total = sum((f.size_bytes or 0) for f in files)
    return render_template("admin/backup.html", n_files=len(files), total=total, n_requests=BookingRequest.query.count(),
                           local=True)


@bp.get("/backup/download")
@admin_required
def backup_download():
    include_files = request.args.get("files") == "1"
    store = get_storage()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        meta = {"format": BACKUP_FORMAT, "made_at": datetime.now(timezone.utc).isoformat(),
                "made_by": current_user.username, "with_files": include_files}
        z.writestr("backup.json", json.dumps(meta, indent=2))
        z.writestr("content.json", json.dumps(build_snapshot(), ensure_ascii=False, indent=1))
        reqs = []
        for r in BookingRequest.query.all():
            d = _req_dict(r)
            d["attachments"] = [_req_dict(a) for a in r.attachments]
            reqs.append(d)
        z.writestr("requests.json", json.dumps(reqs, ensure_ascii=False, indent=1))
        media = [_req_dict(m) for m in MediaFile.query.all()]
        z.writestr("files.json", json.dumps(media, ensure_ascii=False, indent=1))
        if include_files:
            for m in media + [a for r in reqs for a in r["attachments"]]:
                try:
                    if store.exists(m["key"]):
                        info = zipfile.ZipInfo("uploads/" + m["key"], datetime.now().timetuple()[:6])
                        info.compress_type = zipfile.ZIP_STORED  # videos and images don't shrink
                        with store.open(m["key"]) as fh, z.open(info, "w", force_zip64=True) as out:
                            while chunk := fh.read(1024 * 1024):
                                out.write(chunk)
                except (OSError, UploadError):
                    pass
    buf.seek(0)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name=f"jupira-backup-{stamp}.zip")


def _parse_dt(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        return None


@bp.post("/backup/restore")
@admin_required
def backup_restore():
    _check_csrf()
    up = request.files.get("backup")
    if not up or not up.filename:
        flash("Choose a backup .zip first.", "error")
        return redirect(url_for("admin.backup"))
    try:
        z = zipfile.ZipFile(up.stream)
        names = set(z.namelist())
        if "content.json" not in names:
            raise ValueError("This zip is not a Jupira backup (no content.json).")
        content = json.loads(z.read("content.json"))
        validate_snapshot(content)
    except (zipfile.BadZipFile, ValueError, json.JSONDecodeError) as e:
        flash(f"Could not read the backup: {e}", "error")
        return redirect(url_for("admin.backup"))

    parts = request.form.getlist("parts") or ["content"]
    done = []
    if "files" in parts and "files.json" in names:
        store = get_storage()
        added = 0
        try:
            check_room(sum(i.file_size for i in z.infolist() if i.filename.startswith("uploads/")), up.filename)
        except UploadError as e:
            flash(str(e), "error")
            return redirect(url_for("admin.backup"))
        for m in json.loads(z.read("files.json")):
            key = m.get("key") or ""
            if not key or MediaFile.query.filter_by(key=key).first():
                continue
            member = "uploads/" + key
            if member in names:
                try:
                    with z.open(member) as fh:
                        store.save(fh, key, m.get("content_type") or "application/octet-stream")
                except UploadError:
                    continue
            elif not store.exists(key):
                continue  # record without the file: skip, it would be a broken link
            if (m.get("kind") or "") == "image":
                make_variants(key)
            db.session.add(MediaFile(key=key, backend=store.name, original_name=m.get("original_name") or key,
                                     kind=m.get("kind") or "document", content_type=m.get("content_type") or "application/octet-stream",
                                     size_bytes=m.get("size_bytes"), title=m.get("title")))
            added += 1
        db.session.commit()
        done.append(f"{added} files")
    if "content" in parts:
        restore_into_draft(content)
        done.append("site content (into the draft)")
    if "requests" in parts and "requests.json" in names:
        store = get_storage()
        cols = {c.key for c in BookingRequest.__table__.columns} - {"id"}
        added = 0
        for r in json.loads(z.read("requests.json")):
            created = _parse_dt(r.get("created_at"))
            dup = BookingRequest.query.filter_by(name=r.get("name"), plan=r.get("plan")).first()
            if dup:
                continue
            values = {k: v for k, v in r.items() if k in cols}
            for k in ("created_at", "updated_at", "read_at"):
                if k in values:
                    values[k] = _parse_dt(values[k])
            for k in ("deadline", "follow_up_on"):
                if values.get(k):
                    try:
                        values[k] = date.fromisoformat(values[k])
                    except ValueError:
                        values[k] = None
            if created:
                values["created_at"] = created
            req = BookingRequest(**values)
            for a in r.get("attachments") or []:
                key = a.get("key") or ""
                if not key.startswith("booking/") or BookingAttachment.query.filter_by(key=key).first():
                    continue
                if "uploads/" + key in names:
                    with z.open("uploads/" + key) as fh:
                        store.save(fh, key, a.get("content_type") or "application/octet-stream")
                elif not store.exists(key):
                    continue
                req.attachments.append(BookingAttachment(key=key, original_name=(a.get("original_name") or "file")[:255],
                                                         content_type=a.get("content_type") or "application/octet-stream",
                                                         size_bytes=a.get("size_bytes")))
            db.session.add(req)
            added += 1
        db.session.commit()
        done.append(f"{added} requests")
    flash("Restored: " + ", ".join(done) + ". Check the preview, then publish.", "ok")
    return redirect(url_for("admin.backup"))



# ---------- static copy for Netlify ----------

@bp.get("/backup/static-site")
@admin_required
def static_site_download():
    from ..static_export import ExportError, export_zip
    try:
        buf, _summary = export_zip()
    except ExportError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.backup"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name=f"jupira-static-site-{stamp}.zip")
