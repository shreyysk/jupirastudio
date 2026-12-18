import os
import re
from datetime import date

from email_validator import EmailNotValidError, validate_email
from flask import abort, current_app, jsonify, render_template, request, send_file, url_for

from ..content import SETTINGS, lines
from ..extensions import db, limiter
from ..models import CATEGORIES, BookingRequest, MediaFile
from ..site import NAV_LABELS, clean_layout, live_snapshot
from ..storage import INLINE_KINDS, LocalStorage, UploadError, get_storage, media_url
from ..text import headline_words
from . import bp

VIDEO_TYPES = ["Song", "Micro Drama", "Ad", "3D", "AI Film", "Other"]
CONTACT_OPTIONS = ["WhatsApp", "Email"]
PALETTES = [["#5A4E3F", "#25221E", "#C8A97E"], ["#5F6B55", "#262A22", "#8C9A80"], ["#7A5443", "#2B201B", "#B5785A"],
            ["#66615A", "#232120", "#ECE6DA"], ["#45524C", "#1C211E", "#8C9A80"], ["#7A6A4F", "#2A251E", "#C8A97E"]]
PALETTE_COUNT = len(PALETTES)


def _int(value, default):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def site_context(snap, home="", preview=False):
    """What every public page needs: text, menu, contact links."""
    s = {**{x.key: x.default for x in SETTINGS}, **snap["settings"]}  # older snapshots may miss new keys
    layout = clean_layout(snap.get("layout", {}).get("order", []), snap.get("layout", {}).get("hidden", []))
    wa = "".join(ch for ch in s["whatsapp_number"] if ch.isdigit())
    whatsapp_link = f"https://wa.me/{wa}" if wa else None
    if "book" not in layout["hidden"]:
        book_href = f"{home}#book"
    else:
        book_href = whatsapp_link or (f"mailto:{s['contact_email']}" if s.get("contact_email") else f"{home}#top")
    return dict(s=s, lines=lines, layout=layout, nav_labels=NAV_LABELS, book_href=book_href, home=home,
                whatsapp_link=whatsapp_link, preview=preview)


def visible_works(snap):
    return [w for w in snap["works"] if w.get("is_published")]


def case_link(w):
    if w.get("has_case_study") and w.get("slug"):
        return url_for("public.case_study", slug=w["slug"])
    return None


def home_context(snap, preview=False):
    """Template variables for the homepage, from a snapshot (published or draft)."""
    ctx = site_context(snap, preview=preview)
    s = ctx["s"]
    works = visible_works(snap)
    clients = [c for c in snap["clients"] if c.get("is_visible")]
    reviews = [r for r in snap["reviews"] if r.get("is_visible")]

    # Two rows, alternating, as in the design. `idx` is the tile's position in the full list.
    tiles = [{"idx": i, "work": w, "palette": i % PALETTE_COUNT} for i, w in enumerate(works)]
    rows = [tiles[0::2], tiles[1::2]]

    page_data = {
        "videos": [
            {"title": w["title"], "client": w["client_name"], "cat": w["category"],
             "src": media_url(w.get("video_url"), w.get("video_key")),
             "page": None if preview else case_link(w)}
            for w in works
        ],
        "placeholderSeconds": _int(s["placeholder_seconds"], 7) or 7,
        "hint": s["work_hint"],
        "caseLabel": s["case_link_label"],
        "budgets": {"inr": lines(s["budget_inr"]), "usd": lines(s["budget_usd"])},
        "preview": preview,
    }
    ctx.update(
        headline=headline_words(s["hero_line1"], s["hero_line2"]),
        rows=rows,
        categories=CATEGORIES,
        clients=clients,
        open_slots=min(_int(s["clients_open_slots"], 3), 12),
        reviews=reviews,
        steps=snap["steps"],
        video_types=VIDEO_TYPES,
        page_data=page_data,
    )
    return ctx


@bp.get("/")
def index():
    return render_template("public/index.html", **home_context(live_snapshot()))


@bp.get("/work/")
def work_index():
    snap = live_snapshot()
    ctx = site_context(snap, home="/")
    works = [w for w in visible_works(snap) if case_link(w)]
    return render_template("public/work_index.html", works=works, categories=CATEGORIES, case_link=case_link,
                           page_title=f"{ctx['s']['work_index_title']} · Jupira Studio", extra_css=["css/pages.css"], **ctx)


@bp.get("/work/<slug>")
def case_study(slug):
    snap = live_snapshot()
    works = [w for w in visible_works(snap) if case_link(w)]
    idx = next((i for i, w in enumerate(works) if w["slug"] == slug), None)
    if idx is None:
        abort(404)
    w = works[idx]
    ctx = site_context(snap, home="/")
    prev_w = works[idx - 1] if idx > 0 else (works[-1] if len(works) > 1 else None)
    next_w = works[(idx + 1) % len(works)] if len(works) > 1 else None
    credits = []
    for line in lines(w.get("credits")):
        role, _, name = line.partition(":")
        credits.append((role.strip(), name.strip()) if name else ("", role.strip()))
    tags = [t.strip() for t in (w.get("tags") or "").split(",") if t.strip()]
    return render_template("public/case_study.html", w=w, prev_w=prev_w, next_w=next_w, credits=credits, tags=tags,
                           case_link=case_link, palette=PALETTES[idx % PALETTE_COUNT],
                           page_title=f"{w['title']} · Jupira Studio", page_description=w.get("summary") or None,
                           extra_css=["css/pages.css"], **ctx)


@bp.get("/reels")
def reels():
    snap = live_snapshot()
    ctx = site_context(snap, home="/")
    works = visible_works(snap)
    cat = request.args.get("cat")
    if cat in CATEGORIES:
        works = [w for w in works if w["category"] == cat]
    else:
        cat = None
    return render_template("public/reels.html", works=works, categories=CATEGORIES, cat=cat, case_link=case_link,
                           palettes=PALETTES, page_title=f"{ctx['s']['reels_title']} · Jupira Studio",
                           extra_css=["css/pages.css"], **ctx)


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
    variant = re.fullmatch(r"(.+)\.w(\d+)\.webp", key)
    base_key = variant.group(1) if variant else key
    mf = MediaFile.query.filter_by(key=base_key).first()
    if mf is None or (variant and mf.kind != "image"):
        abort(404)
    try:
        path = store.path(key)
    except UploadError:
        abort(404)
    if not os.path.isfile(path):
        abort(404)
    if variant:
        return send_file(path, mimetype="image/webp", conditional=True, max_age=60 * 60 * 24 * 365)
    return send_file(path, mimetype=mf.content_type, conditional=True, max_age=60 * 60 * 24 * 365,
                     as_attachment=mf.kind not in INLINE_KINDS, download_name=mf.original_name)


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
