"""Uploading, finding and deleting admin files."""
from sqlalchemy import or_

from .extensions import db
from .models import Client, MediaFile, Review, Work
from .storage import UploadError, classify, delete_variants, get_storage, make_variants, new_key

SLOT_MODELS = {"works": Work, "clients": Client, "reviews": Review}


def save_upload(file_storage, expect_kind=None, title=None):
    """Store one uploaded file and record it. Raises UploadError for bad files."""
    if not file_storage or not file_storage.filename:
        raise UploadError("No file chosen.")
    name = file_storage.filename.replace("\\", "/").split("/")[-1][:255]
    kind, ext, ctype = classify(name)
    if expect_kind and kind != expect_kind:
        raise UploadError(f"“{name}” is a {kind}, but a {expect_kind} is needed here.")
    store = get_storage()
    key = new_key(kind, ext)
    size = store.save(file_storage.stream, key, ctype)
    if size == 0:
        store.delete(key)
        raise UploadError(f"“{name}” is empty.")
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


def delete_media(mf):
    """Remove the stored file and its record. Caller checks usage first."""
    get_storage().delete(mf.key)
    if mf.kind == "image":
        delete_variants(mf.key)
    db.session.delete(mf)
