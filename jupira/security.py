"""Passwords (argon2id) and security headers."""
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # argon2id with library defaults
# Used when the username does not exist, so a wrong username takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash("not-a-real-password")

MIN_PASSWORD_LENGTH = 12


def hash_password(password):
    return _hasher.hash(password)


def verify_password(stored_hash, password):
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, password) and bool(stored_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(stored_hash):
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    # The design sets animation delays with inline style attributes.
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: https:",
    "media-src 'self' https:",
    "connect-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
])


def admin_csp(upload_origin=None):
    """The admin also checks files before they are sent (blob:) and may send them straight to the bucket."""
    csp = CSP.replace("img-src 'self'", "img-src 'self' blob:").replace("media-src 'self'", "media-src 'self' blob:")
    return csp.replace("connect-src 'self'", f"connect-src 'self' {upload_origin}") if upload_origin else csp


def apply_security_headers(response, is_admin=False, upload_origin=None):
    h = response.headers
    h.setdefault("Content-Security-Policy", admin_csp(upload_origin) if is_admin else CSP)
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if is_admin:
        h["Cache-Control"] = "no-store"
        h["X-Robots-Tag"] = "noindex, nofollow"
    return response
