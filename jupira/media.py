"""Uploading, checking, finding and deleting admin files, and keeping storage inside the free allowance."""
import json

from flask import current_app
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func, or_

from .content import FIXED
from .extensions import db
from .models import BookingAttachment, Client, MediaFile, Review, VideoJob, Work
from .storage import UploadError, classify, delete_variants, get_storage, make_variants, new_key

SLOT_MODELS = {"works": Work, "clients": Client, "reviews": Review}

MB = 1024 * 1024

# The biggest file of each kind the server accepts, in MB. Videos may use the whole MAX_UPLOAD_MB.
KIND_MAX_MB = {"image": 20, "document": 50}

# What a good file looks like in each place. The upload box warns past these; it does not refuse.
# mb = file size, seconds = length, side = longest side in pixels, mbps = video data rate.
ADVICE = {
    "preview": {"mb": 6, "seconds": 15, "side": 1280, "silent": True},
    "video": {"mb": 200, "side": 1920, "mbps": 10},
    "poster": {"mb": 1, "min_side": 1280},
    "logo": {"mb": 1, "min_side": 160},
    "avatar": {"mb": 1, "min_side": 160},
    "file_video": {"mb": 200, "side": 1920, "mbps": 10},
    "file_image": {"mb": 1},
}

STOP_AT = 0.95  # refuse uploads from here on, so visitors' booking files still fit under the free line
WARN_AT = 0.75


def max_mb(kind):
    top = current_app.config["MAX_UPLOAD_MB"]
    return min(KIND_MAX_MB.get(kind, top), top)


def _size(n):
    return f"{n / 1000 ** 3:.1f} GB" if n >= 1000 ** 3 else f"{n / 1000 ** 2:.1f} MB"


def storage_status():
    """How full the storage is. limit is None when there is no free allowance to protect."""
    exact = True
    try:
        used = get_storage().used_bytes()
    except Exception:  # noqa: BLE001 - the bucket did not answer: count what the database knows
        current_app.logger.exception("Could not read the storage size")
        exact = False
        used = sum(db.session.query(func.coalesce(func.sum(m.size_bytes), 0)).scalar() for m in (MediaFile, BookingAttachment))
    used = int(used)
    limit = int(current_app.config.get("STORAGE_LIMIT_GB", 0) * 1000 ** 3) or None
    out = {"used": used, "limit": limit, "exact": exact, "stop": None, "left": None, "percent": 0, "level": "ok"}
    if limit:
        out.update(stop=int(limit * STOP_AT), left=max(0, int(limit * STOP_AT) - used), percent=min(100, used * 100 / limit))
        out["level"] = "full" if used >= limit * STOP_AT else "warn" if used >= limit * WARN_AT else "ok"
    return out


def check_room(size, name="This file"):
    """Raise UploadError when `size` more bytes would go past the free allowance."""
    st = storage_status()
    if st["limit"] and size > st["left"]:
        raise UploadError(f"“{name}” is {_size(size)}, but only {_size(st['left'])} of the free storage is left. "
                          "Delete files you no longer use (Files › Not used), or compress this one first.")


def check_upload(name, size, expect_kind=None, video_mb=None):
    """Every rule that needs only the name and size. Returns (clean name, kind, ext, content type).
    video_mb: a higher limit for films that are made light afterwards."""
    name = (name or "").replace("\\", "/").split("/")[-1][:255]
    kind, ext, ctype = classify(name)
    if expect_kind and kind != expect_kind:
        raise UploadError(f"“{name}” is a {kind}, but a {expect_kind} is needed here.")
    if size <= 0:
        raise UploadError(f"“{name}” is empty.")
    top = video_mb if video_mb and kind == "video" else max_mb(kind)
    if size > top * MB:
        raise UploadError(f"“{name}” is {_size(size)}. The most for {'an' if kind == 'image' else 'a'} {kind} is {top} MB. "
                          "Compress it first; the upload guide shows how.")
    check_room(size, name)
    return name, kind, ext, ctype


def looks_like(ext, start):
    """Do the first bytes match the file name? Catches renamed and broken files."""
    if ext in (".mp4", ".m4v", ".mov", ".avif"):
        return start[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")
    if ext == ".webp":
        return start[:4] == b"RIFF" and start[8:12] == b"WEBP"
    if ext == ".pdf":
        return b"%PDF" in start[:1024]
    magic = {".webm": b"\x1a\x45\xdf\xa3", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG",
             ".gif": b"GIF8", ".zip": b"PK", ".docx": b"PK", ".doc": b"\xd0\xcf\x11\xe0"}.get(ext)
    return magic is None or start.startswith(magic)


def _check_start(name, ext, start):
    if not looks_like(ext, start):
        raise UploadError(f"“{name}” is not a real {ext[1:].upper()} file. Renaming a file does not convert it; "
                          "export it again in the right format.")


# ---------- uploads that go straight from the browser to the bucket ----------

def _tickets():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="direct-upload")


def start_direct(name, size, expect_kind=None):
    """Check a file before it is sent. Returns {url, headers, ticket}, or None to send it through this app."""
    from .optimize import enabled
    name, kind, ext, ctype = check_upload(name, size, expect_kind, current_app.config["MAX_ORIGINAL_MB"] if enabled() else None)
    store = get_storage()
    # Images come through the app because it makes their small copies.
    if kind == "image" or not store.upload_origin():
        return None
    key = new_key(kind, ext)
    url, headers = store.direct_upload(key, ctype)
    ticket = _tickets().dumps({"key": key, "name": name, "size": size})
    return {"url": url, "headers": headers, "ticket": ticket}


def finish_direct(ticket, title=None):
    """Record a file the browser sent to the bucket itself. Safe to call twice."""
    try:
        t = _tickets().loads(ticket or "", max_age=12 * 60 * 60)
    except BadSignature:
        raise UploadError("This upload has expired. Please send the file again.") from None
    done = MediaFile.query.filter_by(key=t["key"]).first()
    if done:
        return done
    store = get_storage()
    found = store.uploaded(t["key"])
    if found is None:
        raise UploadError(f"“{t['name']}” did not arrive. Please send it again.")
    size, start = found
    kind, ext, ctype = classify(t["name"])
    try:
        if size != t["size"]:
            raise UploadError(f"“{t['name']}” arrived incomplete. Please send it again.")
        _check_start(t["name"], ext, start)
    except UploadError:
        store.delete(t["key"])
        raise
    mf = MediaFile(key=t["key"], backend=store.name, original_name=t["name"], kind=kind, content_type=ctype,
                   size_bytes=size, title=title or None)
    db.session.add(mf)
    return mf


# ---------- uploads through this app ----------

def save_upload(file_storage, expect_kind=None, title=None):
    """Store one uploaded file and record it. Raises UploadError for bad files."""
    if not file_storage or not file_storage.filename:
        raise UploadError("No file chosen.")
    stream = file_storage.stream
    size = stream.seek(0, 2)
    stream.seek(0)
    name, kind, ext, ctype = check_upload(file_storage.filename, size, expect_kind)
    _check_start(name, ext, stream.read(1024))
    stream.seek(0)
    store = get_storage()
    key = new_key(kind, ext)
    size = store.save(stream, key, ctype)
    mf = MediaFile(key=key, backend=store.name, original_name=name, kind=kind, content_type=ctype,
                   size_bytes=size, title=(title or None))
    db.session.add(mf)
    if kind == "image":
        make_variants(key)
    return mf


def usage(key):
    """Everything on the site that uses the file with this key."""
    found = []
    works = Work.query.filter(or_(Work.preview_key == key, Work.video_key == key, Work.poster_key == key)).all()
    found += [("works", w.id, f"Work: {w.title}") for w in works]
    found += [("clients", c.id, f"Client: {c.name}") for c in Client.query.filter_by(logo_key=key).all()]
    found += [("reviews", r.id, f"Review: {r.author}") for r in Review.query.filter_by(avatar_key=key).all()]
    return found


def usage_map():
    """{key: [labels]} for every file in use, in three queries."""
    out = {}
    for w in Work.query.all():
        for k in (w.preview_key, w.video_key, w.poster_key):
            if k:
                out.setdefault(k, []).append(("works", w.id, f"Work: {w.title}"))
    for c in Client.query.filter(Client.logo_key.isnot(None)).all():
        out.setdefault(c.logo_key, []).append(("clients", c.id, f"Client: {c.name}"))
    for r in Review.query.filter(Review.avatar_key.isnot(None)).all():
        out.setdefault(r.avatar_key, []).append(("reviews", r.id, f"Review: {r.author}"))
    return out


def in_use():
    """Keys of every file the draft or the live site shows."""
    from .site import live_snapshot
    keys = set(usage_map())
    snap = live_snapshot()
    for part in SLOT_MODELS:
        keys |= {v for item in snap.get(part, []) for k, v in item.items() if k.endswith("_key") and v}
    # A share picture is a link, so look for the key inside the page text and the fixed settings too.
    text = json.dumps([snap.get("settings", {}), FIXED])
    keys |= {k for (k,) in db.session.query(MediaFile.key) if k in text}
    return keys


def delete_media(mf):
    """Remove the stored file and its record. Caller checks usage first."""
    get_storage().delete(mf.key)
    if mf.kind == "image":
        delete_variants(mf.key)
    VideoJob.query.filter_by(media_id=mf.id).delete()
    db.session.delete(mf)
