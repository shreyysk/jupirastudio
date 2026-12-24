import json
import os
import re
from datetime import date, timezone

from email_validator import EmailNotValidError, validate_email
from flask import Response, abort, current_app, jsonify, render_template, request, send_file, url_for

from .. import analytics
from ..content import CATEGORY_PAGE, CATEGORY_SEO, REELS_SEO, SETTINGS, lines
from ..extensions import csrf, db, limiter
from ..mailer import notify_new_request
from ..media import storage_status
from ..models import CATEGORIES, BookingAttachment, BookingRequest, MediaFile
from ..site import NAV_LABELS, clean_layout, live_snapshot, published_version
from ..storage import INLINE_KINDS, UploadError, classify, get_storage, image_url, media_url, new_key
from ..static_export import FAVICONS, ExportError, code_stamp, export_zip
from ..text import headline_words, slugify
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
                whatsapp_link=whatsapp_link, preview=preview, seo=seo_context(s, preview),
                static_export=is_static_export(), api_base=api_base(),
                work_links=[(CATEGORY_PAGE[c][0], url_for("public.reels", cat_slug=slugify(c)),
                             CATEGORY_PAGE[c][1].split(". ")[0].rstrip(".") + ".")
                            for c in used_categories(snap)])


def is_static_export():
    """True while `flask export-static` renders pages. Only settable from inside the app, never over HTTP."""
    return bool(request.environ.get("jupira.static_export"))


def api_base():
    """Where a static copy of the site sends bookings and stats (the Flask server)."""
    if is_static_export():
        return current_app.config.get("PUBLIC_API_URL", "")
    return ""


def allowed_origins():
    cfg = current_app.config
    out = set(cfg.get("BOOKING_ALLOWED_ORIGINS") or [])
    for url in (cfg.get("SITE_URL"), live_snapshot()["settings"].get("site_url")):
        if url:
            parts = url.split("/")
            if len(parts) >= 3:
                out.add("/".join(parts[:3]))
    return out


def cross_origin_ok():
    origin = request.headers.get("Origin")
    return bool(origin) and origin != request.host_url.rstrip("/") and origin in allowed_origins()


@bp.after_app_request
def cors(response):
    # Let the static copy of the site (e.g. on Netlify) send bookings and stats here.
    if request.endpoint in {"public.book", "public.event"} and cross_origin_ok():
        response.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Max-Age"] = "86400"
        response.vary.add("Origin")
    return response


def site_base(s):
    """The site's public address, without a trailing slash."""
    return (s.get("site_url") or current_app.config.get("SITE_URL") or request.url_root).rstrip("/")


def absolute(base, url):
    if not url:
        return None
    if url.startswith(("https://", "http://")):
        return url
    return base + (url if url.startswith("/") else "/" + url)


def verify_code(text):
    """The code from a search engine's ownership tag, whether the whole tag or only the code was pasted."""
    m = re.search(r"""content\s*=\s*["']([^"']+)["']""", text or "")
    code = (m.group(1) if m else text or "").strip()
    return code if re.fullmatch(r"[\w=+/.-]{8,200}", code, re.ASCII) else None


def seo_context(s, preview=False):
    base = site_base(s)
    socials = [u for u in (s.get("youtube_url"), s.get("instagram_url"), s.get("linkedin_url")) if u]
    return {
        "base": base,
        "canonical": base + request.path,
        "image": absolute(base, s.get("share_image") or url_for("static", filename="img/share.png")),
        "noindex": preview or s.get("search_engines") == "no",
        "socials": socials,
        "google_code": verify_code(s.get("google_code")),
        "bing_code": verify_code(s.get("bing_code")),
    }


def org_jsonld(s, seo):
    """The studio and its website, linked together, so Google can show the brand name and where we work."""
    org_id = seo["base"] + "/#studio"
    data = {
        "@type": "ProfessionalService",
        "@id": org_id,
        "name": "Jupira Studio",
        "alternateName": ["Jupira", "JupiraStudio"],
        "logo": absolute(seo["base"], url_for("static", filename="img/icon-512.png")),
        "address": {"@type": "PostalAddress", "addressLocality": "Bangalore", "addressRegion": "Karnataka",
                    "addressCountry": "IN"},
        "areaServed": [{"@type": "Country", "name": "India"}, "Worldwide"],
        "knowsAbout": [c for c in CATEGORIES if c != "Others"],
        "url": seo["base"] + "/",
        "description": s.get("meta_description"),
    }
    if s.get("contact_email"):
        data["email"] = s["contact_email"]
    wa = "".join(ch for ch in s.get("whatsapp_number") or "" if ch.isdigit())
    if wa:
        data["telephone"] = "+" + wa
    if seo["image"]:
        data["image"] = seo["image"]
    if seo["socials"]:
        data["sameAs"] = seo["socials"]
    website = {"@type": "WebSite", "@id": seo["base"] + "/#website", "name": "Jupira Studio",
               "alternateName": "Jupira", "url": seo["base"] + "/", "publisher": {"@id": org_id}}
    return {"@context": "https://schema.org", "@graph": [data, website]}


def visible_works(snap):
    return [w for w in snap["works"] if w.get("is_published")]


def case_link(w):
    if w.get("has_case_study") and w.get("slug"):
        return url_for("public.case_study", slug=w["slug"])
    return None


def used_categories(snap):
    """The video types that have at least one visible work, in the menu's order."""
    used = {w["category"] for w in visible_works(snap)}
    return [c for c in CATEGORIES if c in used]


def iso_duration(text):
    """"1:27" as search engines want it, "PT1M27S". None when it is not a length."""
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", (text or "").strip())
    if not m:
        return None
    h, mins, secs = (int(x or 0) for x in m.groups())
    if not h + mins + secs:
        return None
    return "PT" + (f"{h}H" if h else "") + (f"{mins}M" if mins else "") + (f"{secs}S" if secs else "")


def videos_jsonld(works, cat, seo):
    """The films of a category page, so Google can list them as videos. A film without a file or a cover is left out:
    Google needs a picture and an upload date."""
    keys = [w["video_key"] for w in works if w.get("video_key")]
    added = {m.key: m.created_at for m in MediaFile.query.filter(MediaFile.key.in_(keys))} if keys else {}
    out = []
    for w in works:
        src = media_url(w.get("video_url"), w.get("video_key"))
        poster = image_url(w.get("poster_url"), w.get("poster_key"), 960)
        when = added.get(w.get("video_key"))
        if not (src and poster and when):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)  # SQLite forgets the time zone
        video = {
            "@type": "VideoObject",
            "name": w["title"],
            "description": w.get("summary") or f"{w['title']}: {CATEGORY_PAGE[cat][0]} by Jupira Studio, "
                                               "a video studio in Bangalore, India.",
            "thumbnailUrl": absolute(seo["base"], poster),
            "uploadDate": when.isoformat(timespec="seconds"),
            "contentUrl": absolute(seo["base"], src),
            "publisher": {"@type": "Organization", "@id": seo["base"] + "/#studio", "name": "Jupira Studio",
                          "url": seo["base"] + "/"},
        }
        length = iso_duration(w.get("duration"))
        if length:
            video["duration"] = length
        out.append(video)
    return out


def reels_jsonld(works, cat, seo):
    """Where the page sits in the site (Home > Our work > Ads), and the films of a category page."""
    trail = [("Jupira Studio", seo["base"] + "/"), ("Our work", seo["base"] + url_for("public.reels"))]
    if cat:
        trail.append((CATEGORY_PAGE[cat][0], seo["canonical"]))
    crumbs = {"@type": "BreadcrumbList",
              "itemListElement": [{"@type": "ListItem", "position": i, "name": name, "item": url}
                                  for i, (name, url) in enumerate(trail, 1)]}
    return {"@context": "https://schema.org", "@graph": [crumbs] + (videos_jsonld(works, cat, seo) if cat else [])}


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
             "loop": media_url(w.get("preview_url"), w.get("preview_key")),
             "poster": image_url(w.get("poster_url"), w.get("poster_key"), 480),
             "page": None if preview else case_link(w)}
            for w in works
        ],
        "placeholderSeconds": _int(s["placeholder_seconds"], 7) or 7,
        "hint": s["work_hint"],
        "caseLabel": s["case_link_label"],
        "budgets": {"inr": lines(s["budget_inr"]), "usd": lines(s["budget_usd"])},
        "preview": preview,
        "maxFiles": current_app.config["BOOKING_MAX_FILES"],
        "maxFileMb": current_app.config["BOOKING_MAX_FILE_MB"],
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
        extra_css=["css/book.css"],
    )
    return ctx


@bp.get("/")
def index():
    ctx = home_context(live_snapshot())
    ctx["jsonld"] = org_jsonld(ctx["s"], ctx["seo"])
    return render_template("public/index.html", **ctx)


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
    seo = ctx["seo"]
    poster = image_url(w.get("poster_url"), w.get("poster_key"), 1600)
    if poster:
        seo["image"] = absolute(seo["base"], poster)
    jsonld = {
        "@context": "https://schema.org",
        "@type": "CreativeWork",
        "name": w["title"],
        "url": seo["canonical"],
        "genre": w.get("category"),
        "creator": {"@type": "Organization", "name": "Jupira Studio", "url": seo["base"] + "/"},
    }
    if w.get("summary"):
        jsonld["description"] = w["summary"]
    if w.get("client_name"):
        jsonld["sourceOrganization"] = {"@type": "Organization", "name": w["client_name"]}
    if w.get("year"):
        jsonld["dateCreated"] = str(w["year"])
    if seo["image"]:
        jsonld["image"] = seo["image"]
    if tags:
        jsonld["keywords"] = ", ".join(tags)
    return render_template("public/case_study.html", w=w, prev_w=prev_w, next_w=next_w, credits=credits, tags=tags,
                           case_link=case_link, palette=PALETTES[idx % PALETTE_COUNT], jsonld=jsonld, og_type="article",
                           page_title=f"{w['title']} · Jupira Studio", page_description=w.get("summary") or None,
                           extra_css=["css/pages.css"], **ctx)


CATEGORY_SLUGS = {slugify(c): c for c in CATEGORIES}


@bp.get("/reels")
@bp.get("/reels/<cat_slug>")
def reels(cat_slug=None):
    snap = live_snapshot()
    ctx = site_context(snap, home="/")
    works = visible_works(snap)
    cat = CATEGORY_SLUGS.get(cat_slug) if cat_slug else request.args.get("cat")
    if cat_slug and cat is None:
        abort(404)
    if cat in CATEGORIES:
        works = [w for w in works if w["category"] == cat]
    else:
        cat = None
    title, description = CATEGORY_SEO.get(cat, REELS_SEO)
    if not works:
        ctx["seo"]["noindex"] = True  # an empty page is no use in search results
    if cat:
        ctx["seo"]["canonical"] = ctx["seo"]["base"] + url_for("public.reels", cat_slug=slugify(cat))
    heading, about = CATEGORY_PAGE[cat] if cat else (ctx["s"]["reels_title"], None)
    return render_template("public/reels.html", works=works, categories=CATEGORIES, cat=cat, case_link=case_link,
                           cat_slug=slugify, heading=heading, about=about, jsonld=reels_jsonld(works, cat, ctx["seo"]),
                           palettes=PALETTES, page_title=f"{title} | Jupira Studio", page_description=description,
                           extra_css=["css/pages.css"], **ctx)


@bp.before_app_request
def small_public_requests():
    # Big uploads are only for the admin; everything public stays tiny.
    prefix = current_app.config.get("ADMIN_URL_PREFIX")
    if prefix and request.path.startswith(prefix + "/"):
        return
    if request.path == "/book" and request.mimetype == "multipart/form-data":
        cfg = current_app.config
        request.max_content_length = cfg["BOOKING_MAX_FILES"] * cfg["BOOKING_MAX_FILE_MB"] * 1024 * 1024 + 1024 * 1024
    else:
        request.max_content_length = current_app.config["PUBLIC_MAX_CONTENT_LENGTH"]


@bp.get("/media/<path:key>")
def media(key):
    """Serve an uploaded file (from disk, or a signed link to the bucket when it has no public address)."""
    store = get_storage()
    variant = re.fullmatch(r"(.+)\.w(\d+)\.webp", key)
    base_key = variant.group(1) if variant else key
    mf = MediaFile.query.filter_by(key=base_key).first()
    if mf is None or (variant and mf.kind != "image"):
        abort(404)
    try:
        if variant:
            return store.send(key, "image/webp")
        return store.send(key, mf.content_type, download_name=mf.original_name, as_attachment=mf.kind not in INLINE_KINDS)
    except UploadError:
        abort(404)


@bp.get("/healthz")
def healthz():
    return {"ok": True}


# ---------- the published site for the free host ----------
# The "Publish site" GitHub workflow asks for the version often and fetches the files only when it changed.
# Both carry nothing that is not already public: they hold the published pages, never the draft.

def _feed_version():
    cfg = current_app.config
    if cfg["ENV_NAME"] == "production" and cfg["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        return None  # the live database is not connected; never hand out the starter content instead
    v = published_version()
    return f"{v.id}-{v.data_hash[:16]}-{code_stamp()}" if v else None


@bp.get("/site-feed/version")
@limiter.limit("60 per hour")
def site_feed_version():
    version = _feed_version()
    if not version:
        return jsonify(ok=False, error="Nothing is published yet."), 503
    # the commit lets the "Publish site" workflow see that a new release has started
    resp = jsonify(ok=True, version=version, commit=current_app.config["GIT_COMMIT"])
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.get("/site-feed/site.zip")
@limiter.limit("12 per hour")
def site_feed_zip():
    version = _feed_version()
    if not version:
        abort(503)
    try:
        buf, _summary = export_zip()
    except ExportError as e:
        current_app.logger.error("Site feed: %s", e)
        abort(503)
    resp = send_file(buf, mimetype="application/zip", as_attachment=True, download_name="site.zip")
    resp.headers["X-Site-Version"] = version
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.get("/favicon.ico")
@bp.get("/favicon.png")
def favicon():
    return current_app.send_static_file(FAVICONS[request.path.lstrip("/")])


@bp.get("/robots.txt")
def robots():
    s = {**{x.key: x.default for x in SETTINGS}, **live_snapshot()["settings"]}
    if s.get("search_engines") == "no":
        body = "User-agent: *\nDisallow: /\n"
    else:
        # The admin address is secret, so it is not listed here; its pages send "noindex" instead.
        body = f"User-agent: *\nAllow: /\n\nSitemap: {site_base(s)}/sitemap.xml\n"
    return Response(body, mimetype="text/plain")


@bp.get("/sitemap.xml")
def sitemap():
    snap = live_snapshot()
    s = {**{x.key: x.default for x in SETTINGS}, **snap["settings"]}
    base = site_base(s)
    v = published_version()
    lastmod = v.created_at.date().isoformat() if v and v.created_at else None
    urls = [base + "/"]
    cases = [case_link(w) for w in visible_works(snap) if case_link(w)]
    if cases:
        urls.append(base + url_for("public.work_index"))
        urls += [base + c for c in cases]
    if visible_works(snap):
        urls.append(base + url_for("public.reels"))
        urls += [base + url_for("public.reels", cat_slug=slugify(c)) for c in used_categories(snap)]
    if s.get("search_engines") == "no":
        urls = []
    xml = render_template("public/sitemap.xml", urls=urls, lastmod=lastmod)
    return Response(xml, mimetype="application/xml")


@bp.post("/e")
@csrf.exempt
@limiter.limit("300 per hour")
def event():
    """Tiny beacon from site.js: a video was played, a case study was opened."""
    try:
        data = json.loads(request.get_data(cache=False, as_text=True)[:2000] or "{}")
    except ValueError:
        return "", 204
    if not isinstance(data, dict):
        return "", 204
    kind, label = data.get("k"), data.get("l")
    if kind == "pv":
        if cross_origin_ok() and isinstance(label, str):
            analytics.record_static_view(label, data.get("r"), data.get("u"))
            db.session.commit()
        return "", 204
    if kind not in analytics.EVENT_KINDS or not isinstance(label, str):
        return "", 204
    known = {w["title"] for w in visible_works(live_snapshot())}
    if kind in {"play", "case", "reel"} and label not in known:
        return "", 204  # only count real works, so nobody can fill the stats with junk
    analytics.record_event(kind, label)
    db.session.commit()
    return "", 204


def _clean(value, max_len):
    return (value or "").strip()[:max_len]


def typed_amount(value, currency):
    """An amount the visitor typed instead of picking a range, written one way ("₹1,50,000"). None if it isn't one."""
    if not re.fullmatch(r"[₹$]?\s?[0-9][0-9,]*", value):
        return None
    number = int(re.sub(r"[^0-9]", "", value))
    if not 0 < number < 10**9:
        return None
    if currency == "USD":
        return f"${number:,}"
    head, tail = str(number)[:-3], str(number)[-3:]
    head = re.sub(r"(?<=[0-9])(?=(?:[0-9]{2})+$)", ",", head)  # Indian grouping: 12,34,567
    return "₹" + (f"{head},{tail}" if head else tail)


@bp.route("/book", methods=["POST", "OPTIONS"])
@csrf.exempt
@limiter.limit(lambda: current_app.config["BOOKING_RATE_LIMIT"], exempt_when=lambda: request.method == "OPTIONS")
def book():
    if request.method == "OPTIONS":
        return "", 204
    # Same-site posts carry a CSRF token. The static copy of the site (another origin) cannot,
    # so it is accepted only from the origins listed in BOOKING_ALLOWED_ORIGINS / the site address.
    if current_app.config.get("WTF_CSRF_ENABLED", True) and not cross_origin_ok():
        csrf.protect()
    if request.mimetype == "multipart/form-data":
        try:
            data = json.loads(request.form.get("payload") or "{}")
        except ValueError:
            data = {}
        uploads = [f for f in request.files.getlist("files") if f and f.filename]
    else:
        data = request.get_json(silent=True) or {}
        uploads = []
    if not isinstance(data, dict):
        data = {}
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
    budgets = lines(s["budget_inr"]) if currency == "INR" else lines(s["budget_usd"])
    if budget not in budgets:
        budget = typed_amount(budget, currency)
    if currency not in {"INR", "USD"} or not budget:
        missing.append("budget")
    if missing:
        return jsonify(ok=False, error="Please add: " + ", ".join(missing)), 400

    cfg = current_app.config
    if len(uploads) > cfg["BOOKING_MAX_FILES"]:
        return jsonify(ok=False, error=f"Please send at most {cfg['BOOKING_MAX_FILES']} files."), 400
    for f in uploads:
        try:
            classify(f.filename)
        except UploadError:
            return jsonify(ok=False, error=f"“{_clean(f.filename, 80)}” is not a file type we accept. "
                                           "Please send images, videos, PDF, Word, text or zip files."), 400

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
        source=_clean(data.get("source"), 200) or None,
        landing=_clean(data.get("landing"), 300) or None,
    )
    db.session.add(req)

    saved = []
    store = get_storage()
    limit = cfg["BOOKING_MAX_FILE_MB"] * 1024 * 1024
    try:
        if uploads:
            room = storage_status()
            sent = sum(f.stream.seek(0, 2) for f in uploads)
            for f in uploads:
                f.stream.seek(0)
            if room["limit"] and room["used"] + sent > room["limit"]:
                raise UploadError("We can't take files right now. Please paste a link to them (Google Drive, "
                                  "WeTransfer…) under Reference videos and send again.")
        for f in uploads:
            _kind, ext, ctype = classify(f.filename)
            key = new_key("booking", ext)
            size = store.save(f.stream, key, ctype)
            saved.append(key)
            if size > limit:
                raise UploadError(f"Each file can be up to {cfg['BOOKING_MAX_FILE_MB']} MB.")
            req.attachments.append(BookingAttachment(key=key, original_name=_clean(os.path.basename(f.filename), 255),
                                                     content_type=ctype, size_bytes=size))
        if req.attachments:
            req.attachment_names = "\n".join(a.original_name for a in req.attachments)
        analytics.record_event("booking", video_type, count_bots=True)
        db.session.commit()
    except UploadError as e:
        db.session.rollback()
        for key in saved:
            store.delete(key)
        return jsonify(ok=False, error=str(e)), 400
    except Exception:
        db.session.rollback()
        for key in saved:
            store.delete(key)
        raise

    try:
        link = url_for("admin.request_view", item_id=req.id, _external=True) if "admin" in current_app.blueprints else None
        notify_new_request(req, s, admin_link=link)
    except Exception:  # noqa: BLE001 - the request is saved; email is a bonus
        current_app.logger.exception("Could not send the new-request email")
    return jsonify(ok=True)
