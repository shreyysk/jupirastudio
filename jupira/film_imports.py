"""Puts finished films on the site without anyone signing in, for when the admin has no computer at hand.

The "Import films" workflow on GitHub (scripts/import_films.py) makes the light film, trailer and cover, and calls this.
It proves who it is with a token signed by GitHub, exactly like "Optimize video", and can only be started by someone who
may already change the site's code. It can add a work, give an existing one
new files, or hide one; it can't read or delete anything.
"""
import copy

from flask import current_app
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .extensions import db
from .media import check_room, looks_like
from .models import CATEGORIES, MediaFile, Work
from .optimize import RESULTS, JobError
from .site import build_snapshot, live_snapshot, publish, published_version
from .storage import get_storage, make_variants, new_key
from .text import slugify

WORKFLOW = "import-films.yml"
SLOTS = {"main": "video", "loop": "preview", "cover": "poster"}


def _tickets():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="film-import")


def links(sizes):
    """Links for putting one film, its trailer and its cover into the bucket, and a ticket to hand in afterwards."""
    if not isinstance(sizes, dict) or set(sizes) != set(RESULTS) or not all(type(n) is int and n > 0 for n in sizes.values()):
        raise JobError("Bad request")
    check_room(sum(sizes.values()), "This film")
    store, out, keys = get_storage(), {}, {}
    for name, (kind, ext, ctype) in RESULTS.items():
        keys[name] = new_key(kind, ext)
        url, headers = store.direct_upload(keys[name], ctype)
        out[name] = {"url": url, "headers": headers}
    return {"links": out, "ticket": _tickets().dumps({"keys": keys, "sizes": sizes})}


def finish(ticket, title, category, seconds):
    """Use the files that arrived for the work with this title, or for a new one. Only the draft changes. -> work id"""
    try:
        t = _tickets().loads(ticket or "", max_age=2 * 60 * 60)
    except BadSignature:
        raise JobError("This upload has expired.") from None
    title = title.strip() if isinstance(title, str) else ""
    if not 0 < len(title) <= 120 or category not in CATEGORIES or type(seconds) is not int or not 0 < seconds < 10 ** 5:
        raise JobError("Bad request")
    keys, store = t["keys"], get_storage()
    done = Work.query.filter_by(video_key=keys["main"]).first()
    if done:  # a repeated answer
        return done.id
    for name, key in keys.items():
        found = store.uploaded(key)
        if not found or found[0] != t["sizes"][name] or not looks_like(RESULTS[name][1], found[1]):
            raise JobError("The film did not arrive in the storage.")
    work = Work.query.filter(db.func.lower(Work.title) == title.lower()).order_by(Work.is_published.desc(), Work.id).first()
    if work is None:
        last = db.session.query(db.func.max(Work.sort_order)).scalar()
        work = Work(title=title, category=category, slug=_free_slug(title), sort_order=(last or 0) + 1, is_published=True)
        db.session.add(work)
    for name, slot in SLOTS.items():
        kind, ext, ctype = RESULTS[name]
        db.session.add(MediaFile(key=keys[name], backend=store.name, original_name=f"{slugify(title)}-{name}{ext}", kind=kind,
                                 content_type=ctype, size_bytes=t["sizes"][name],
                                 title=title if name == "main" else f"{title} · {name}"))
        setattr(work, f"{slot}_key", keys[name])
        setattr(work, f"{slot}_url", None)
    work.category = category
    work.duration = f"{seconds // 60}:{seconds % 60:02d}"
    make_variants(keys["cover"])
    db.session.commit()
    return work.id


def _free_slug(title):
    base = slug = slugify(title)
    n = 2
    while Work.query.filter_by(slug=slug).first():
        slug, n = f"{base}-{n}", n + 1
    return slug


def publish_works(ids, hide=None):
    """Put only these works live, and take the works with the titles in hide off the site (they stay in the admin).
    Other unpublished edits in the admin stay drafts."""
    hide = hide or []
    if not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids) \
            or not isinstance(hide, list) or not all(isinstance(t, str) for t in hide):
        raise JobError("Bad request")
    if published_version() is None:
        raise JobError("Nothing is published yet, so publish in the admin first.")
    draft = {w["id"]: w for w in build_snapshot()["works"]}
    if not set(ids) <= set(draft):
        raise JobError("A work was deleted in the meantime.")
    data = copy.deepcopy(live_snapshot())
    works = {w["id"]: w for w in data["works"]}
    for title in hide:
        found = [i for i, w in works.items() if w["title"].lower() == title.strip().lower() and i not in ids]
        if not found:
            raise JobError("A work to hide is not on the site.")
        for i in found:
            works[i]["is_published"] = False
            if i in draft:
                db.session.get(Work, i).is_published = False
    works.update({i: draft[i] for i in ids})
    data["works"] = sorted(works.values(), key=lambda w: (w["sort_order"], w["id"]))
    return publish(f"Added {len(ids)} film{'s' if len(ids) != 1 else ''} from GitHub", data=data)
