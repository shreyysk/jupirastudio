"""Draft, publish, versions and the data the public pages are drawn from.

How it works:
- Admins always edit the *draft*: the normal tables (works, clients, ...).
- "Publish" freezes the draft into a SiteVersion row (JSON). Visitors only ever
  see the published SiteVersion, so half-finished edits never show.
- Every publish is kept, so any older version can be previewed, restored into
  the draft, or published again.
- Until the first publish, visitors see the draft (so a fresh install works).
"""
import hashlib
import json
from datetime import date, datetime

from .content import SETTINGS, load_settings, save_setting
from .extensions import db
from .models import Client, ProcessStep, Review, SiteSetting, SiteVersion, Work

SNAPSHOT_FORMAT = 1

# Homepage sections that can be reordered or hidden. The hero always comes first
# and the footer last.
SECTIONS = [
    ("work", "Work (video grid)"),
    ("about", "About"),
    ("process", "Process"),
    ("clients", "Clients & reviews"),
    ("book", "Book your project"),
]
SECTION_KEYS = [k for k, _ in SECTIONS]
NAV_LABELS = {"work": "Work", "about": "About", "process": "Process", "clients": "Clients"}

CONTENT_MODELS = {"works": Work, "clients": Client, "reviews": Review, "steps": ProcessStep}
_SKIP_COLUMNS = {"created_at", "updated_at"}


# ---------- layout (section order / hidden sections) ----------

def load_layout():
    rows = {r.key: r.value for r in SiteSetting.query.filter(SiteSetting.key.in_(["layout_order", "layout_hidden"]))}
    return clean_layout(
        (rows.get("layout_order") or "").split(","),
        (rows.get("layout_hidden") or "").split(","),
    )


def clean_layout(order, hidden):
    order = [k for k in order if k in SECTION_KEYS]
    order = list(dict.fromkeys(order)) + [k for k in SECTION_KEYS if k not in order]
    hidden = sorted({k for k in hidden if k in SECTION_KEYS})
    return {"order": order, "hidden": hidden}


def save_layout(order, hidden):
    layout = clean_layout(order, hidden)
    for key, value in (("layout_order", ",".join(layout["order"])), ("layout_hidden", ",".join(layout["hidden"]))):
        row = db.session.get(SiteSetting, key)
        if row is None:
            row = SiteSetting(key=key, setting_group="layout")
            db.session.add(row)
        row.value = value
    return layout


# ---------- snapshots ----------

def _jsonable(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _row_dict(obj):
    return {c.key: _jsonable(getattr(obj, c.key)) for c in obj.__table__.columns if c.key not in _SKIP_COLUMNS}


def build_snapshot():
    """The whole draft as one JSON-friendly dict."""
    data = {"format": SNAPSHOT_FORMAT, "settings": load_settings(), "layout": load_layout()}
    for name, model in CONTENT_MODELS.items():
        data[name] = [_row_dict(o) for o in model.query.order_by(model.sort_order, model.id).all()]
    return data


def snapshot_hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def published_version():
    return SiteVersion.query.filter_by(is_published=True).order_by(SiteVersion.id.desc()).first()


_cache = {}


def live_snapshot():
    """What visitors see: the published version, or the draft before the first publish."""
    v = published_version()
    if v is None:
        return build_snapshot()
    if _cache.get("key") != (v.id, v.data_hash):
        _cache.clear()
        _cache.update(key=(v.id, v.data_hash), data=json.loads(v.data))
    return _cache["data"]


def has_unpublished_changes():
    v = published_version()
    if v is None:
        return True
    return snapshot_hash(build_snapshot()) != v.data_hash


def publish(note="", user=None, data=None):
    data = data if data is not None else build_snapshot()
    SiteVersion.query.filter_by(is_published=True).update({"is_published": False})
    v = SiteVersion(note=(note or "").strip()[:200] or None, created_by=getattr(user, "username", None),
                    data=json.dumps(data, ensure_ascii=False), data_hash=snapshot_hash(data), is_published=True)
    db.session.add(v)
    db.session.commit()
    return v


def publish_existing(version, user=None):
    """Make an older version live again (recorded as a new version, so history stays honest)."""
    return publish(note=f"Published again: version {version.id}", user=user, data=json.loads(version.data))


def validate_snapshot(data):
    if not isinstance(data, dict) or data.get("format") != SNAPSHOT_FORMAT:
        raise ValueError("This is not a Jupira content file.")
    for name in CONTENT_MODELS:
        if not isinstance(data.get(name), list):
            raise ValueError(f"The file has no {name}.")
    if not isinstance(data.get("settings"), dict):
        raise ValueError("The file has no page text.")


def restore_into_draft(data):
    """Replace the draft with a snapshot. Nothing goes live until the next publish."""
    validate_snapshot(data)
    for name, model in CONTENT_MODELS.items():
        model.query.delete()
        cols = {c.key: c for c in model.__table__.columns if c.key not in _SKIP_COLUMNS}
        for row in data[name]:
            values = {}
            for k, v in row.items():
                if k not in cols:
                    continue  # column from a newer/older version of the app
                if v is not None and isinstance(cols[k].type, db.Date):
                    v = date.fromisoformat(v)
                values[k] = v
            db.session.add(model(**values))
    known = {s.key for s in SETTINGS}
    for key, value in data["settings"].items():
        if key in known and isinstance(value, str):
            save_setting(key, value)
    layout = data.get("layout") or {}
    save_layout(layout.get("order") or [], layout.get("hidden") or [])
    db.session.commit()
