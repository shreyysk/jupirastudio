"""Privacy-friendly visitor stats, built in.

- No cookies, no third-party scripts, no IP addresses saved.
- A visitor is counted with a hash of (secret, today's date, IP, browser). The
  date is part of it, so the same person cannot be followed from one day to the next.
- Visitors who send "Do Not Track" or "Global Privacy Control" are not counted.
- Bots and link previews are skipped.

Page views are recorded on the server after each public page. Video plays and
case-study clicks come from a tiny beacon in site.js (POST /e).
"""
import hashlib
import hmac
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

from flask import current_app, request
from sqlalchemy import func

from .extensions import db
from .models import BookingRequest, PageView, SiteEvent

BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|preview|facebookexternalhit|embedly|whatsapp|telegram|discord|skype|"
    r"jupira-export|headless|lighthouse|curl|wget|python-requests|httpx|go-http|java/|okhttp|monitor|uptime|pingdom",
    re.I,
)
EVENT_KINDS = {"play", "case", "reel", "book_open"}
TRACKED_ENDPOINTS = {"public.index", "public.work_index", "public.case_study", "public.reels"}


def enabled():
    return bool(current_app.config.get("ANALYTICS_ENABLED", True))


def _opted_out():
    return request.headers.get("DNT") == "1" or request.headers.get("Sec-GPC") == "1"


def _is_bot():
    ua = request.headers.get("User-Agent", "")
    return not ua or bool(BOT_RE.search(ua))


def visitor_hash(today=None):
    today = today or date.today()
    key = (current_app.config["SECRET_KEY"] + "|analytics|" + today.isoformat()).encode()
    raw = f"{request.remote_addr}|{request.headers.get('User-Agent', '')}".encode()
    return hmac.new(key, raw, hashlib.sha256).hexdigest()[:32]


def _device():
    ua = request.headers.get("User-Agent", "").lower()
    if "ipad" in ua or "tablet" in ua:
        return "tablet"
    if "mobi" in ua or "android" in ua or "iphone" in ua:
        return "mobile"
    return "desktop"


def referrer_host():
    ref = request.headers.get("Referer", "")
    if not ref:
        return None
    try:
        host = (urlsplit(ref).hostname or "").lower()
    except ValueError:
        return None
    if not host or host == (request.host.split(":")[0].lower()):
        return None
    return host.removeprefix("www.")[:200]


def utm_source():
    val = (request.args.get("utm_source") or request.args.get("ref") or "").strip().lower()
    return re.sub(r"[^a-z0-9._-]", "", val)[:100] or None


def should_track():
    return enabled() and request.method == "GET" and not _opted_out() and not _is_bot()


def record_page_view(response):
    """after_request hook: count successful public page views."""
    try:
        if (response.status_code != 200 or request.endpoint not in TRACKED_ENDPOINTS
                or not response.mimetype == "text/html" or not should_track()):
            return response
        today = date.today()
        db.session.add(PageView(day=today, path=request.path[:300], referrer=referrer_host(), utm_source=utm_source(),
                                device=_device(), visitor=visitor_hash(today)))
        db.session.commit()
    except Exception:  # noqa: BLE001 - stats must never break a page
        db.session.rollback()
        current_app.logger.exception("Could not record a page view")
    return response


STATIC_PATH_RE = re.compile(r"^/(work/([a-z0-9-]+)?|reels(/[a-z0-9-]+)?)?$")


def record_static_view(path, ref=None, utm=None):
    """A page view reported by the static copy of the site (it has no server of its own)."""
    if not enabled() or _opted_out() or _is_bot():
        return
    path = path.split("?")[0].removesuffix(".html")
    if not STATIC_PATH_RE.match(path):
        return
    host = None
    if isinstance(ref, str) and ref:
        host = re.sub(r"[^a-z0-9.-]", "", ref.lower()).removeprefix("www.")[:200] or None
    src = re.sub(r"[^a-z0-9._-]", "", utm.lower())[:100] if isinstance(utm, str) else ""
    today = date.today()
    db.session.add(PageView(day=today, path=path, referrer=host, utm_source=src or None, device=_device(),
                            visitor=visitor_hash(today)))


def record_event(kind, label=None, count_bots=False):
    if not enabled() or kind not in EVENT_KINDS | {"booking"}:
        return
    if not count_bots and (_opted_out() or _is_bot()):
        return
    today = date.today()
    db.session.add(SiteEvent(day=today, kind=kind, label=(label or "")[:200] or None, visitor=visitor_hash(today)))


def first_touch():
    """Where a booking visitor came from, best guess: utm/ref in the page they sent from, else the referrer."""
    ref = request.headers.get("Referer", "")
    try:
        parts = urlsplit(ref)
    except ValueError:
        return None, None
    m = re.search(r"(?:^|&)(?:utm_source|ref)=([^&]+)", parts.query or "")
    source = m.group(1)[:100] if m else None
    return source, (parts.path or None)


def prune(keep_days=None):
    keep_days = keep_days or current_app.config.get("ANALYTICS_KEEP_DAYS", 400)
    cutoff = date.today() - timedelta(days=keep_days)
    n = PageView.query.filter(PageView.day < cutoff).delete(synchronize_session=False)
    n += SiteEvent.query.filter(SiteEvent.day < cutoff).delete(synchronize_session=False)
    db.session.commit()
    return n


# ---------- reports for the admin ----------

def _top(column, start, model=PageView, extra=None, limit=10):
    q = db.session.query(column, func.count()).filter(model.day >= start)
    if extra is not None:
        q = q.filter(extra)
    return q.group_by(column).order_by(func.count().desc()).limit(limit).all()


def report(days=30):
    days = max(1, min(int(days), 400))
    today = date.today()
    start = today - timedelta(days=days - 1)
    prev_start = start - timedelta(days=days)

    views = PageView.query.filter(PageView.day >= start).count()
    # A visitor hash changes daily, so "visitors" = visitor-days (like most cookie-free tools).
    visitors = db.session.query(PageView.day, PageView.visitor).filter(PageView.day >= start).distinct().count()
    prev_visitors = (db.session.query(PageView.day, PageView.visitor)
                     .filter(PageView.day >= prev_start, PageView.day < start).distinct().count())
    bookings = BookingRequest.query.filter(BookingRequest.created_at >= datetime.combine(start, datetime.min.time(),
                                                                                        tzinfo=timezone.utc)).count()
    plays = SiteEvent.query.filter(SiteEvent.day >= start, SiteEvent.kind == "play").count()

    per_day = dict(db.session.query(PageView.day, func.count(func.distinct(PageView.visitor)))
                   .filter(PageView.day >= start).group_by(PageView.day).all())
    series = []
    for i in range(days):
        d = start + timedelta(days=i)
        series.append((d, per_day.get(d, 0)))
    peak = max([n for _d, n in series] + [1])

    return dict(
        days=days, start=start, views=views, visitors=visitors, prev_visitors=prev_visitors,
        bookings=bookings, plays=plays,
        conversion=(bookings / visitors * 100) if visitors else 0.0,
        series=series, peak=peak,
        pages=_top(PageView.path, start),
        referrers=_top(PageView.referrer, start, extra=PageView.referrer.isnot(None)),
        sources=_top(PageView.utm_source, start, extra=PageView.utm_source.isnot(None)),
        devices=_top(PageView.device, start),
        videos=_top(SiteEvent.label, start, model=SiteEvent, extra=(SiteEvent.kind == "play")),
        cases=_top(SiteEvent.label, start, model=SiteEvent, extra=(SiteEvent.kind == "case")),
        lead_sources=(db.session.query(BookingRequest.source, func.count())
                      .filter(BookingRequest.created_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc))
                      .group_by(BookingRequest.source).order_by(func.count().desc()).limit(10).all()),
    )
