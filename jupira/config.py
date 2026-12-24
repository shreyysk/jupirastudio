"""App configuration, read from environment variables (see .env.example)."""
import os
import re
from datetime import timedelta

from dotenv import load_dotenv

# Read .env before the Config class below reads os.environ.
# JUPIRA_ENV_FILE=.env.production points the commands at the live database and bucket instead.
load_dotenv(os.environ.get("JUPIRA_ENV_FILE") or None)


def _bool(name, default=False):
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "instance"))
        os.makedirs(base, exist_ok=True)
        return "sqlite:///" + os.path.join(base, "jupira.db")
    # Railway / Heroku style URLs use the old "postgres://" scheme.
    # Hosts (Railway, Render, Neon, Supabase) hand out "postgres://" or "postgresql://" URLs;
    # point both at the psycopg 3 driver that requirements.txt installs.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    return url


def normalize_prefix(raw):
    """Turn 'my-secret-door' or '/my-secret-door/' into '/my-secret-door'.

    Returns None when the prefix is missing or unsafe, which turns the admin off.
    """
    if not raw:
        return None
    raw = "/" + raw.strip().strip("/")
    if not re.fullmatch(r"(/[A-Za-z0-9_\-]+)+", raw):
        return None
    if raw.lower() in {"/admin", "/login", "/static", "/api"}:
        # Too easy to guess; the whole point is that the URL is not obvious.
        return None
    return raw


class Config:
    ENV_NAME = os.environ.get("APP_ENV", "development")
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-change-me"

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Admin lives under a hidden prefix. No prefix set = no admin routes at all.
    ADMIN_URL_PREFIX = normalize_prefix(os.environ.get("ADMIN_URL_PREFIX"))
    # Given to the only admin on startup if they have no email yet, so "Forgot password?" works for them.
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip()

    # Turns on the one-time "first admin" page at <prefix>/setup. It only works while no admin exists.
    ADMIN_SETUP = _bool("ADMIN_SETUP", False)

    # Sessions: short, http-only, secure cookies.
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.environ.get("ADMIN_SESSION_MINUTES", "30"))
    )
    SESSION_COOKIE_NAME = "jupira_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", ENV_NAME == "production")
    SESSION_REFRESH_EACH_REQUEST = True
    REMEMBER_COOKIE_DURATION = timedelta(seconds=0)  # Flask-Login's own cookie is not used
    # "Remember this device" keeps a browser signed in this long (see accounts.py).
    REMEMBER_DEVICE_DAYS = int(os.environ.get("REMEMBER_DEVICE_DAYS", "30"))
    # Emailed codes work this long.
    CODE_MINUTES = 10
    # This many wrong passwords in a row pause the account, whichever address they come from.
    LOGIN_MAX_FAILURES = int(os.environ.get("LOGIN_MAX_FAILURES", "10"))
    LOGIN_LOCK_MINUTES = int(os.environ.get("LOGIN_LOCK_MINUTES", "15"))

    # Static files are linked with a version stamp (see asset()), so they can be cached for a year.
    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24 * 365
    WTF_CSRF_TIME_LIMIT = 60 * 60
    # Biggest admin upload (videos). Public requests get a much smaller limit.
    MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "500"))
    # Biggest full-quality film when light versions are made by themselves (see optimize.py). It goes straight to the
    # bucket and is removed afterwards. One upload to R2 can't pass 5 GB, and GitHub's machine needs room for it.
    MAX_ORIGINAL_MB = int(os.environ.get("MAX_ORIGINAL_MB", "4000"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    PUBLIC_MAX_CONTENT_LENGTH = 64 * 1024

    # Rate limits. Use a shared store (e.g. redis://...) when running more than one worker.
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
    LOGIN_RATE_LIMIT = os.environ.get("LOGIN_RATE_LIMIT", "5 per minute;20 per hour")
    BOOKING_RATE_LIMIT = os.environ.get("BOOKING_RATE_LIMIT", "5 per hour")

    # Set to the number of proxies in front of the app (Railway, Cloudflare...) so
    # client IPs and https are detected correctly.
    TRUSTED_PROXIES = int(os.environ.get("TRUSTED_PROXIES", "0"))

    # Uploaded files are stored here and served at /media/...
    STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "local").strip().lower() or "local"
    # Free storage allowance. The admin shows a meter and refuses uploads just before it is full, because
    # Cloudflare R2 has no off switch of its own: past the free 10 GB it starts charging. 0 = no limit.
    STORAGE_LIMIT_GB = float(os.environ.get("STORAGE_LIMIT_GB", "").strip() or (10 if STORAGE_BACKEND == "s3" else 0))
    # Only for STORAGE_BACKEND=s3 (Cloudflare R2, AWS S3, Backblaze B2, Wasabi, MinIO...).
    S3_BUCKET = os.environ.get("S3_BUCKET", "").strip()
    S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "").strip()  # R2: https://<account id>.r2.cloudflarestorage.com
    S3_REGION = os.environ.get("S3_REGION", "auto").strip()
    S3_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY_ID", "").strip()
    S3_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_ACCESS_KEY", "").strip()
    S3_PUBLIC_URL = os.environ.get("S3_PUBLIC_URL", "").strip().rstrip("/")  # e.g. https://media.jupirastudio.com
    S3_PRIVATE_BUCKET = os.environ.get("S3_PRIVATE_BUCKET", "").strip()  # optional: booking files go here
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "instance", "uploads"))

    # Files visitors attach to the booking form. They are private: only admins can download them.
    BOOKING_MAX_FILES = int(os.environ.get("BOOKING_MAX_FILES", "5"))
    BOOKING_MAX_FILE_MB = int(os.environ.get("BOOKING_MAX_FILE_MB", "25"))

    # Email alerts for new booking requests. Leave MAIL_SERVER empty to switch email off.
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "").strip()
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_SECURITY = os.environ.get("MAIL_SECURITY", "starttls").lower()  # starttls | ssl | none
    MAIL_FROM = os.environ.get("MAIL_FROM", "")
    MAIL_ALERT_TO = [x.strip() for x in os.environ.get("MAIL_ALERT_TO", "").split(",") if x.strip()]
    MAIL_SEND_ASYNC = True
    # Or send through Resend's web API (https://resend.com) instead of SMTP. Needed on hosts that
    # block mail ports, such as Render's free plan. When set, it is used instead of MAIL_SERVER.
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()

    # Built-in visitor stats. No cookies, no IP addresses stored. Set ANALYTICS=off to switch off.
    ANALYTICS_ENABLED = _bool("ANALYTICS", True)
    ANALYTICS_KEEP_DAYS = int(os.environ.get("ANALYTICS_KEEP_DAYS", "400"))

    # The public address of the site, used in share cards, the sitemap and emails.
    # It can also be set in the admin under Page text > Search & sharing.
    SITE_URL = os.environ.get("SITE_URL", "").strip().rstrip("/")

    # Static copy of the public site (e.g. on Netlify), made with `flask export-static`.
    # PUBLIC_API_URL is this Flask server's public address; the static booking form posts there.
    PUBLIC_API_URL = os.environ.get("PUBLIC_API_URL", "").strip().rstrip("/")
    # Lets the admin's Publish button start the "Publish site" workflow, which updates the static copy.
    # It also starts "Optimize video", which makes light versions of uploaded films (see optimize.py).
    # A fine-grained GitHub key for this repository only, with the Actions permission (read and write).
    GITHUB_PUBLISH_KEY = os.environ.get("GITHUB_PUBLISH_KEY", "").strip()
    GIT_COMMIT = os.environ.get("RENDER_GIT_COMMIT", "").strip()  # set by Render: what this server was built from
    GITHUB_REPO = os.environ.get("GITHUB_REPO", "shreyysk/jupirastudio").strip()
    # Other sites allowed to send bookings here, comma separated (SITE_URL is always allowed).
    BOOKING_ALLOWED_ORIGINS = [x.strip().rstrip("/") for x in os.environ.get("BOOKING_ALLOWED_ORIGINS", "").split(",")
                               if x.strip()]


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ADMIN_URL_PREFIX = "/studio-door-test"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    SESSION_COOKIE_SECURE = False
    MAIL_SEND_ASYNC = False
    STORAGE_BACKEND = "local"
    STORAGE_LIMIT_GB = 0
    MAIL_SERVER = ""
    RESEND_API_KEY = ""
    GITHUB_PUBLISH_KEY = ""
    PUBLIC_API_URL = ""
    ADMIN_EMAIL = ""
    MAIL_ALERT_TO = []
