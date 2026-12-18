"""App configuration, read from environment variables (see .env.example)."""
import os
import re
from datetime import timedelta

from dotenv import load_dotenv

# Read .env before the Config class below reads os.environ.
load_dotenv()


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
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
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
    TOTP_ISSUER = os.environ.get("TOTP_ISSUER", "Jupira Studio")

    # Sessions: short, http-only, secure cookies.
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.environ.get("ADMIN_SESSION_MINUTES", "30"))
    )
    SESSION_COOKIE_NAME = "jupira_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", ENV_NAME == "production")
    SESSION_REFRESH_EACH_REQUEST = True
    REMEMBER_COOKIE_DURATION = timedelta(seconds=0)

    WTF_CSRF_TIME_LIMIT = 60 * 60
    # Biggest admin upload (videos). Public requests get a much smaller limit.
    MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "500"))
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

    # Uploaded files: "local" (instance/uploads, served at /media/...) or "r2" (Cloudflare R2).
    STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "local").strip().lower()
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "instance", "uploads"))
    R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "")
    R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "")
    R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "")
    R2_BUCKET = os.environ.get("R2_BUCKET", "")
    # Public address of the bucket, e.g. https://pub-xxxx.r2.dev or https://media.jupirastudio.com
    R2_PUBLIC_URL = os.environ.get("R2_PUBLIC_URL", "")


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ADMIN_URL_PREFIX = "/studio-door-test"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    SESSION_COOKIE_SECURE = False
    STORAGE_BACKEND = "local"
