"""Makes uploaded films light, by itself: a web version, a short silent loop and a cover picture.

The free app server is far too small for video work, so GitHub does it, which is free for a public repository:

1. A video arrives in the bucket. start() records a VideoJob and starts the "Optimize video" workflow.
2. The workflow (scripts/optimize_video.py) asks this app for the film, works on it, and puts the results in the bucket.
   It proves who it is with a token signed by GitHub, so there is no password to set up or to leak.
3. finish() switches everything from the original to the light version, fills the empty loop, cover and length of the
   work, and removes the original so that the free storage lasts. Nothing goes live until the admin publishes.
"""
from datetime import timedelta, timezone

from flask import current_app

from .deploy import start_workflow
from .extensions import db
from .media import ADVICE, MB, check_room, in_use, looks_like, usage
from .models import MediaFile, VideoJob, Work, utcnow
from .site import live_snapshot, published_version
from .storage import get_storage, make_variants, new_key

WORKFLOW = "optimize-video.yml"
ISSUER = "https://token.actions.githubusercontent.com"
# After this long without a word, something went wrong on GitHub's side and the admin may try again.
GIVE_UP = {"waiting": timedelta(minutes=45), "working": timedelta(hours=3, minutes=15)}
RESULTS = {"main": ("video", ".mp4", "video/mp4"), "loop": ("video", ".mp4", "video/mp4"),
           "cover": ("image", ".jpg", "image/jpeg")}


class JobError(ValueError):
    """Something the worker asked for can't be done. The text is safe to show the admin."""


def enabled():
    c = current_app.config
    return bool(c["GITHUB_PUBLISH_KEY"] and c["PUBLIC_API_URL"] and c["STORAGE_BACKEND"] == "s3")


# ---------- the admin's side ----------

def start(mf, place="", again=False):
    """Begin making a light version. place: the slot it was uploaded for ("video", "preview" or "")."""
    if not enabled() or mf.kind != "video":
        return None
    job = VideoJob.query.filter_by(media_id=mf.id).first()
    if job and not (again and state(job) == "failed"):
        return job
    if not job and not again and place == "preview" and mf.key.endswith((".mp4", ".webm")) \
            and (mf.size_bytes or 0) <= ADVICE["preview"]["mb"] * MB:
        return None  # a ready-made loop
    if not job:
        job = VideoJob(media_id=mf.id, place=place if place in ("video", "preview") else "")
        db.session.add(job)
    job.state, job.note, job.updated_at = "waiting", None, utcnow()
    db.session.commit()
    started, why = start_workflow(WORKFLOW, {"job": str(job.id)})
    if not started:
        job.state, job.note = "failed", f"It could not start: {why}."
        db.session.commit()
    return job


def state(job):
    limit = GIVE_UP.get(job.state)
    if limit:
        seen = job.updated_at if job.updated_at.tzinfo else job.updated_at.replace(tzinfo=timezone.utc)
        if utcnow() - seen > limit:
            return "failed"
    return job.state


def describe(job):
    """(state, a sentence for the admin)."""
    now = state(job)
    if now == "waiting":
        return now, "Waiting to be made light. This usually starts within a minute or two."
    if now == "working":
        return now, "Being made light now. A few minutes for a short film, longer for a long one. You can close this page."
    if now == "failed":
        return now, f"The light version was not made. {job.note or 'It took too long.'} The film you uploaded is still used."
    return now, job.note or "The light version is ready."


def notes():
    """{file key: (state, sentence)} for every video that is not finished."""
    rows = db.session.query(VideoJob, MediaFile.key).join(MediaFile, MediaFile.id == VideoJob.media_id) \
        .filter(VideoJob.state != "done").all()
    return {key: describe(job) for job, key in rows}


def not_ready():
    """Titles of shown works whose film or loop is still being made light."""
    busy = {k for k, (s, _t) in notes().items() if s in GIVE_UP}
    return [w.title for w in Work.query.filter_by(is_published=True) if {w.video_key, w.preview_key} & busy] if busy else []


def fill(work, mf):
    """Give a work the loop, cover and length made from its film, wherever it has none."""
    job = VideoJob.query.filter_by(media_id=mf.id, state="done").first()
    if not job:
        return
    for slot, key in (("preview", job.loop_key), ("poster", job.cover_key)):
        if key and not getattr(work, f"{slot}_key") and not getattr(work, f"{slot}_url") \
                and MediaFile.query.filter_by(key=key).first():
            setattr(work, f"{slot}_key", key)
    if job.seconds and not work.duration:
        work.duration = f"{job.seconds // 60}:{job.seconds % 60:02d}"


# ---------- the worker's side ----------

_keys = None


def from_worker(token, workflow=WORKFLOW):
    """Is this token GitHub's word that our own workflow, as it is on main, is asking?"""
    global _keys
    import jwt
    repo = current_app.config["GITHUB_REPO"]
    try:
        if _keys is None:
            _keys = jwt.PyJWKClient(ISSUER + "/.well-known/jwks", timeout=10)
        claims = jwt.decode(token, _keys.get_signing_key_from_jwt(token).key, algorithms=["RS256"], issuer=ISSUER,
                            audience=current_app.config["PUBLIC_API_URL"], options={"require": ["exp", "iat", "aud", "iss"]})
    except jwt.PyJWTError as e:
        current_app.logger.warning("Refused a video worker: %s", type(e).__name__)
        return False
    return (str(claims.get("repository", "")).lower() == repo.lower()
            and str(claims.get("workflow_ref", "")).lower() == f"{repo}/.github/workflows/{workflow}@refs/heads/main".lower()
            and claims.get("event_name") == "workflow_dispatch")


def _media(job):
    return db.session.get(MediaFile, job.media_id)


def begin(job):
    """What the worker needs: a link to the film, and what to make of it."""
    mf = _media(job)
    job.state, job.note = "working", None
    job.updated_at = utcnow()
    used = Work.query.filter_by(video_key=mf.key).first() is not None
    db.session.commit()
    return {"url": get_storage().signed_url(mf.key), "size": mf.size_bytes,
            "make": "loop" if job.place == "preview" else "film",
            # A short light clip dropped into Files is most likely a ready-made loop: leave it alone.
            "always_extras": job.place == "video" or used}


def links(job, sizes):
    """Links for putting the results into the bucket."""
    if not sizes or not set(sizes) <= set(RESULTS) or not all(type(n) is int and n > 0 for n in sizes.values()):
        raise JobError("Bad request")
    check_room(sum(sizes.values()), "The light version")
    store = get_storage()
    out = {}
    for name in RESULTS:
        old = getattr(job, f"{name}_key")
        if old:  # left behind by an attempt that broke off
            store.delete(old)
        key = None
        if name in sizes:
            kind, ext, ctype = RESULTS[name]
            key = new_key(kind, ext)
            url, headers = store.direct_upload(key, ctype)
            out[name] = {"url": url, "headers": headers}
        setattr(job, f"{name}_key", key)
    job.updated_at = utcnow()
    db.session.commit()
    return out


def _arrived(key, ext):
    found = get_storage().uploaded(key)
    if not found or not looks_like(ext, found[1]):
        raise JobError("The light version did not arrive in the storage.")
    return found[0]


def finish(job, seconds):
    """Use the results everywhere the original was used."""
    store, mf = get_storage(), _media(job)
    sizes = {n: _arrived(getattr(job, f"{n}_key"), RESULTS[n][1]) for n in RESULTS if getattr(job, f"{n}_key")}
    name = mf.title or mf.original_name.rsplit(".", 1)[0]
    before, original = mf.size_bytes or 0, None
    if job.main_key:
        original = mf.key
        for section, item_id, _label in usage(original):
            if section == "works":
                work = db.session.get(Work, item_id)
                for slot in ("video_key", "preview_key"):
                    if getattr(work, slot) == original:
                        setattr(work, slot, job.main_key)
        live = published_version() is not None and any(
            original in (w.get("video_key"), w.get("preview_key")) for w in live_snapshot().get("works", []))
        mf.key, mf.size_bytes, mf.content_type = job.main_key, sizes["main"], "video/mp4"
        if live:  # visitors still watch the original until the next publish
            db.session.flush()
            db.session.add(MediaFile(key=original, backend=mf.backend, original_name=mf.original_name, kind="video",
                                     content_type=store_type(original), size_bytes=before, title=f"Original · {name}"[:200]))
            original = None
        mf.original_name = mf.original_name.rsplit(".", 1)[0] + ".mp4"
    for part in ("loop", "cover"):
        key = getattr(job, f"{part}_key")
        if key:
            kind, ext, ctype = RESULTS[part]
            db.session.add(MediaFile(key=key, backend=store.name, original_name=f"{part}{ext}", kind=kind, content_type=ctype,
                                     size_bytes=sizes[part], title=f"{name[:180]} · {part}"))
            if part == "cover":
                make_variants(key)
    job.state, job.seconds = "done", seconds
    if job.main_key:
        job.note = f"Made light: {_mb(before)} became {_mb(sizes['main'])}."
    else:
        job.note = "This film was already light, so it was left as it is."
    if job.loop_key and job.cover_key:
        job.note += " A preview loop and a cover were made from it."
    db.session.flush()
    for work in Work.query.filter_by(video_key=mf.key):
        fill(work, mf)
    db.session.commit()
    if original and original not in in_use():
        store.delete(original)


def store_type(key):
    from .storage import classify
    return classify(key)[2]


def _mb(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def fail(job, why):
    job.state, job.note = "failed", why[:300]
    db.session.commit()
