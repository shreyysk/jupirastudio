import os
from datetime import date

from email_validator import EmailNotValidError, validate_email
from flask import abort, current_app, jsonify, render_template, request, send_file

from ..content import SETTINGS, lines
from ..extensions import db, limiter
from ..models import CATEGORIES, BookingRequest, MediaFile
from ..site import NAV_LABELS, clean_layout, live_snapshot
from ..storage import INLINE_KINDS, LocalStorage, UploadError, get_storage, media_url
from ..text import headline_words
from . import bp

VIDEO_TYPES = ["Song", "Micro Drama", "Ad", "3D", "AI Film", "Other"]
CONTACT_OPTIONS = ["WhatsApp", "Email"]
PALETTE_COUNT = 6


def _int(value, default):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def home_context(snap, preview=False):
    """Template variables for the homepage, from a snapshot (published or draft)."""
    s = {**{x.key: x.default for x in SETTINGS}, **snap["settings"]}  # older snapshots may miss new keys
    works = [w for w in snap["works"] if w.get("is_published")]
    clients = [c for c in snap["clients"] if c.get("is_visible")]
    reviews = [r for r in snap["reviews"] if r.get("is_visible")]
    steps = snap["steps"]
    layout = clean_layout(snap.get("layout", {}).get("order", []), snap.get("layout", {}).get("hidden", []))

    # Two rows, alternating, as in the design. `idx` is the tile's position in the full list.
    tiles = [{"idx": i, "work": w, "palette": i % PALETTE_COUNT} for i, w in enumerate(works)]
    rows = [tiles[0::2], tiles[1::2]]

    wa = "".join(ch for ch in s["whatsapp_number"] if ch.isdigit())
    whatsapp_link = f"https://wa.me/{wa}" if wa else None
    if "book" not in layout["hidden"]:
        book_href = "#book"
    else:
        book_href = whatsapp_link or (f"mailto:{s['contact_email']}" if s.get("contact_email") else "#top")

    page_data = {
        "videos": [
            {"title": w["title"], "client": w["client_name"], "cat": w["category"],
             "src": media_url(w.get("video_url"), w.get("video_key"))}
            for w in works
        ],
        "placeholderSeconds": _int(s["placeholder_seconds"], 7) or 7,
        "hint": s["work_hint"],
        "budgets": {"inr": lines(s["budget_inr"]), "usd": lines(s["budget_usd"])},
        "preview": preview,
    }
    return dict(
        s=s,
        lines=lines,
        layout=layout,
        nav_labels=NAV_LABELS,
        book_href=book_href,
        headline=headline_words(s["hero_line1"], s["hero_line2"]),
        rows=rows,
        categories=CATEGORIES,
        clients=clients,
        open_slots=min(_int(s["clients_open_slots"], 3), 12),
        reviews=reviews,
        steps=steps,
        video_types=VIDEO_TYPES,
        page_data=page_data,
        whatsapp_link=whatsapp_link,
        preview=preview,
    )


@bp.get("/")
def index():
    return render_template("public/index.html", **home_context(live_snapshot()))


@bp.before_app_request
def small_public_requests():
    # Big uploads are only for the admin; everything public stays tiny.
    prefix = current_app.config.get("ADMIN_URL_PREFIX")
    if not (prefix and request.path.startswith(prefix + "/")):
        request.max_content_length = current_app.config["PUBLIC_MAX_CONTENT_LENGTH"]


@bp.get("/media/<path:key>")
def media(key):
    """Serve uploaded files when they are stored on this server (STORAGE_BACKEND=local)."""
    store = get_storage()
    if not isinstance(store, LocalStorage):
        abort(404)
    mf = MediaFile.query.filter_by(key=key).first()
    if mf is None:
        abort(404)
    try:
        path = store.path(key)
    except UploadError:
        abort(404)
    if not os.path.isfile(path):
        abort(404)
    resp = send_file(path, mimetype=mf.content_type, conditional=True, max_age=60 * 60 * 24 * 365,
                     as_attachment=mf.kind not in INLINE_KINDS, download_name=mf.original_name)
    return resp


@bp.get("/healthz")
def healthz():
    return {"ok": True}


def _clean(value, max_len):
    return (value or "").strip()[:max_len]


@bp.post("/book")
@limiter.limit(lambda: current_app.config["BOOKING_RATE_LIMIT"])
def book():
    data = request.get_json(silent=True) or {}
    s = {**{x.key: x.default for x in SETTINGS}, **live_snapshot()["settings"]}

    # Honeypot: real people never fill this hidden field.
    if _clean(data.get("company_site"), 200):
        return jsonify(ok=True)

    name = _clean(data.get("name"), 120)
    email = _clean(data.get("email"), 254)
    whatsapp = _clean(data.get("whatsapp"), 40)
    contact_via = _clean(data.get("contact_via"), 20)
    video_type = _clean(data.get("video_type"), 40)
    length = _clean(data.get("length"), 40)
    plan = _clean(data.get("plan"), 5000)
    currency = _clean(data.get("currency"), 3).upper()
    budget = _clean(data.get("budget"), 40)
    refs = [_clean(r, 500) for r in (data.get("references") or [])[:10] if isinstance(r, str)]
    refs = [r for r in refs if r.startswith(("http://", "https://"))]
    files = [_clean(f, 200) for f in (data.get("attachments") or [])[:20] if isinstance(f, str)]

    missing = []
    if not name:
        missing.append("name")
    if not email and not whatsapp:
        missing.append("email or WhatsApp")
    if video_type not in VIDEO_TYPES:
        missing.append("video type")
    if not plan:
        missing.append("your plan")
    budgets = lines(s["budget_inr"]) if currency == "INR" else lines(s["budget_usd"])
    if currency not in {"INR", "USD"} or budget not in budgets:
        missing.append("budget")
    if missing:
        return jsonify(ok=False, error="Please add: " + ", ".join(missing)), 400

    if email:
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError:
            return jsonify(ok=False, error="Please check your email address"), 400

    deadline = None
    raw_deadline = _clean(data.get("deadline"), 10)
    if raw_deadline:
        try:
            deadline = date.fromisoformat(raw_deadline)
        except ValueError:
            deadline = None

    req = BookingRequest(
        name=name,
        email=email or None,
        whatsapp=whatsapp or None,
        contact_via=contact_via if contact_via in CONTACT_OPTIONS else "WhatsApp",
        video_type=video_type,
        length=length if length in lines(s["video_lengths"]) else None,
        deadline=deadline,
        plan=plan,
        reference_links="\n".join(refs) or None,
        attachment_names="\n".join(f for f in files if f) or None,
        currency=currency,
        budget=budget,
        ip_address=request.remote_addr,
    )
    db.session.add(req)
    db.session.commit()
    return jsonify(ok=True)
