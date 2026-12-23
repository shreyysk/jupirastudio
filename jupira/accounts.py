"""Admin accounts: sign-in checks, remembered devices and one-time codes sent by email.

The rules that keep a password-only sign-in safe live here:

- Wrong passwords are counted per account in the database, and the account pauses for a while.
- A remembered device is a random token. Only its hash is stored, so it can be listed and revoked.
- One-time codes are short-lived, work once, allow a few tries, and are tied to the browser that asked.
- Nothing here tells a visitor whether an account exists: callers get the same answer either way.
"""
import hashlib
import hmac
import secrets
import threading
from datetime import timedelta

from flask import current_app, g, request
from sqlalchemy import func, or_, update

from .extensions import db
from .mailer import send_mail
from .models import AdminCode, AdminDevice, AdminUser, utcnow
from .security import hash_password, password_needs_rehash, verify_password

DEVICE_COOKIE = "jupira_device"
MAX_CODE_TRIES = 5
CODES_PER_HOUR = 3
CODES_PER_DAY = 10
RESET, EMAIL = "reset", "email"


def token_hash(token):
    """For long random tokens. They can't be guessed, so a plain fast hash is enough."""
    return hashlib.sha256(token.encode()).hexdigest()


def _code_hash(request_hash, code):
    """Six digits are quick to guess from a leaked hash, so the hash also needs the server's secret key."""
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"admin-code:{request_hash}:{code}".encode(), hashlib.sha256).hexdigest()


def _run(statement):
    # The database decides (its rows may have changed since they were loaded), so skip matching in Python.
    return db.session.execute(statement, execution_options={"synchronize_session": False})


def normalize(text):
    return (text or "").strip().lower()


def find_admin(identifier):
    """The admin with this username or (confirmed) email."""
    name = normalize(identifier)
    if not name:
        return None
    return AdminUser.query.filter_by(username=name).first() or AdminUser.query.filter_by(email=name).first()


# ---------- password sign-in ----------

def check_sign_in(identifier, password):
    """Return the admin if the details are right and the account is not paused, else None."""
    user = find_admin(identifier)
    ok = verify_password(user.password_hash if user else None, password)
    now = utcnow()
    not_locked = or_(AdminUser.locked_until.is_(None), AdminUser.locked_until <= now)
    if ok and user.is_active:
        # Checked in the database, so tries sent at the same moment can't slip past a pause.
        done = _run(update(AdminUser).where(AdminUser.id == user.id, not_locked).values(
            failed_logins=0, locked_until=None, last_login_at=now))
        if done.rowcount:
            if password_needs_rehash(user.password_hash):
                user.password_hash = hash_password(password)
            db.session.commit()
            return user
        db.session.rollback()
        return None
    # The same work runs for unknown names (it matches no row), so the timing gives nothing away.
    uid = user.id if user else -1
    _run(update(AdminUser).where(AdminUser.id == uid, not_locked).values(
        failed_logins=AdminUser.failed_logins + 1))
    _run(update(AdminUser).where(
        AdminUser.id == uid, not_locked, AdminUser.failed_logins >= current_app.config["LOGIN_MAX_FAILURES"]).values(
        failed_logins=0, locked_until=now + timedelta(minutes=current_app.config["LOGIN_LOCK_MINUTES"])))
    db.session.commit()
    return None


def set_password(user, password):
    """Change the password, lift any pause and end every session, remembered device and open code."""
    user.password_hash = hash_password(password)
    user.failed_logins = 0
    user.locked_until = None
    AdminCode.query.filter_by(admin_id=user.id).delete(synchronize_session=False)
    end_all_sessions(user)


def end_all_sessions(user):
    user.session_version += 1
    AdminDevice.query.filter_by(admin_id=user.id).delete(synchronize_session=False)
    db.session.commit()


# ---------- remembered devices ----------

def _device_label(ua):
    browser = next((name for key, name in [
        ("Edg", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox", "Firefox"),
        ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari")] if key in ua), "Browser")
    system = next((name for key, name in [
        ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Mac OS", "Mac"),
        ("CrOS", "Chromebook"), ("Linux", "Linux")] if key in ua), "unknown device")
    return f"{browser} on {system}"


def remember_device(user, response):
    """Keep this browser signed in: store the hash, give the browser the token."""
    forget_this_device()
    now = utcnow()
    AdminDevice.query.filter(AdminDevice.expires_at <= now).delete(synchronize_session=False)
    days = current_app.config["REMEMBER_DEVICE_DAYS"]
    token = secrets.token_urlsafe(32)
    db.session.add(AdminDevice(admin_id=user.id, token_hash=token_hash(token), last_used_at=now,
                               label=_device_label(request.user_agent.string or ""), expires_at=now + timedelta(days=days)))
    db.session.commit()
    response.set_cookie(DEVICE_COOKIE, token, max_age=days * 86400, **_cookie_options())


def _cookie_options():
    # Only sent to the admin's own address, never readable by scripts.
    return {"path": current_app.config["ADMIN_URL_PREFIX"], "httponly": True, "samesite": "Lax",
            "secure": current_app.config["SESSION_COOKIE_SECURE"]}


def clear_device_cookie(response):
    response.delete_cookie(DEVICE_COOKIE, **_cookie_options())


def admin_from_device():
    """The admin this browser is remembered for, if any. Looked up on every request, so revoking works at once."""
    token = request.cookies.get(DEVICE_COOKIE)
    if not token:
        return None
    device = AdminDevice.query.filter(AdminDevice.token_hash == token_hash(token),
                                      AdminDevice.expires_at > utcnow()).first()
    user = db.session.get(AdminUser, device.admin_id) if device else None
    if user is None or not user.is_active:
        return None
    g.admin_device_id = device.id
    return user


def touch_device():
    """Note when a remembered device was last used, at most once an hour."""
    device_id = g.get("admin_device_id")
    if device_id:
        now = utcnow()
        done = _run(update(AdminDevice).where(
            AdminDevice.id == device_id, AdminDevice.last_used_at < now - timedelta(hours=1)).values(last_used_at=now))
        if done.rowcount:
            db.session.commit()


def forget_this_device():
    token = request.cookies.get(DEVICE_COOKIE)
    if token:
        AdminDevice.query.filter_by(token_hash=token_hash(token)).delete(synchronize_session=False)
        db.session.commit()


def devices_of(user):
    return AdminDevice.query.filter(AdminDevice.admin_id == user.id, AdminDevice.expires_at > utcnow()).order_by(
        AdminDevice.last_used_at.desc()).all()


# ---------- one-time codes by email ----------

def _new_code(user, purpose, email, request_token):
    """Store a new code and return it, or None when this account has asked for too many."""
    now = utcnow()
    AdminCode.query.filter(AdminCode.created_at < now - timedelta(days=1)).delete(synchronize_session=False)
    mine = db.session.query(func.count(AdminCode.id)).filter(AdminCode.admin_id == user.id, AdminCode.purpose == purpose)
    if (mine.scalar() >= CODES_PER_DAY
            or mine.filter(AdminCode.created_at > now - timedelta(hours=1)).scalar() >= CODES_PER_HOUR):
        db.session.commit()
        return None
    code = f"{secrets.randbelow(10 ** 6):06d}"
    rh = token_hash(request_token)
    db.session.add(AdminCode(admin_id=user.id, purpose=purpose, email=email, request_hash=rh, code_hash=_code_hash(rh, code),
                             created_at=now, expires_at=now + timedelta(minutes=current_app.config["CODE_MINUTES"])))
    db.session.commit()
    return code


def _use_code(purpose, request_token, code):
    """Return the code's row if it is right, and use it up. Otherwise count the try and return None."""
    rh = token_hash(request_token or "")
    # Count the try first, in one step, so tries sent at the same moment can't get past the limit.
    counted = _run(update(AdminCode).where(
        AdminCode.request_hash == rh, AdminCode.purpose == purpose, AdminCode.used_at.is_(None),
        AdminCode.attempts < MAX_CODE_TRIES, AdminCode.expires_at > utcnow()).values(attempts=AdminCode.attempts + 1))
    db.session.commit()
    row = AdminCode.query.filter_by(request_hash=rh).first()
    good = hmac.compare_digest(row.code_hash if row else "0" * 64, _code_hash(rh, "".join((code or "").split())))
    if not (counted.rowcount and good):
        return None
    used = _run(update(AdminCode).where(AdminCode.id == row.id, AdminCode.used_at.is_(None)).values(
        used_at=utcnow()))
    db.session.commit()
    return row if used.rowcount else None


def _code_text(code, why):
    return (f"Your Jupira Studio admin code is {code}\n\n{why}\n"
            f"It works once, for {current_app.config['CODE_MINUTES']} minutes, in the browser where you asked for it.\n\n"
            "Never share this code. If you did not ask for it, you can ignore this email.")


def request_reset(identifier):
    """Email a reset code if the account exists. Always returns a token for the browser to keep.

    The lookup and the email happen in the background, so the answer takes the same time either way.
    """
    app = current_app._get_current_object()
    token = secrets.token_urlsafe(32)

    def run():
        with app.app_context():
            try:
                user = find_admin(identifier)
                if user is None or not user.is_active or not user.email:
                    app.logger.warning("Password reset asked for an account that is unknown, off or has no email")
                    return
                code = _new_code(user, RESET, user.email, token)
                if code is None:
                    app.logger.warning("Too many password reset codes asked for %s", user.username)
                    return
                send_mail([user.email], "Reset your Jupira Studio password",
                          _code_text(code, "Use it to choose a new password."), wait=True)
            except Exception:  # noqa: BLE001 - the visitor must not see a difference
                app.logger.exception("Could not send a password reset code")

    if app.config.get("MAIL_SEND_ASYNC", True):
        threading.Thread(target=run, name="reset", daemon=True).start()
    else:
        run()
    return token


def finish_reset(token, code, password):
    row = _use_code(RESET, token, code)
    user = db.session.get(AdminUser, row.admin_id) if row else None
    if user is None or not user.is_active:
        return None
    set_password(user, password)
    notify_password_changed(user)
    return user


def notify_password_changed(user):
    if user.email:
        send_mail([user.email], "Your Jupira Studio password was changed",
                  f"The admin password for {user.username} was just changed, and every device was signed out.\n\n"
                  "If this was not you, use \"Forgot password?\" on the sign-in page right away.")


def request_email_change(user, email):
    """Send a code to the new address. Returns the token to keep, or None when too many were asked for.

    Mail errors are raised: only a signed-in admin gets here, and they need to see what is wrong.
    """
    token = secrets.token_urlsafe(32)
    code = _new_code(user, EMAIL, email, token)
    if code is None:
        return None
    send_mail([email], "Confirm your Jupira Studio admin email",
              _code_text(code, "Use it to confirm this address for signing in and password resets."), wait=True)
    return token


def finish_email_change(user, token, code):
    """Returns the new address once the code is right, else None."""
    row = _use_code(EMAIL, token, code)
    if row is None or row.admin_id != user.id or email_taken(row.email, user):
        return None
    old, new = user.email, row.email
    user.email = new
    AdminCode.query.filter_by(admin_id=user.id, purpose=RESET).delete(synchronize_session=False)  # these went to the old address
    db.session.commit()
    if old and old != new:
        send_mail([old], "Your Jupira Studio admin email was changed",
                  f"The admin account {user.username} now uses a different email address.\n\n"
                  "If this was not you, sign in and change your password right away.")
    return new


def email_taken(email, user=None):
    q = AdminUser.query.filter(or_(AdminUser.email == email, AdminUser.username == email))
    if user is not None:
        q = q.filter(AdminUser.id != user.id)
    return q.first() is not None


def adopt_admin_email():
    """Give the only admin the ADMIN_EMAIL address when they have none yet.

    For hosts without a command line: resets work before that admin has opened their account page.
    """
    email = normalize(current_app.config.get("ADMIN_EMAIL"))
    admins = AdminUser.query.limit(2).all()
    if "@" not in email or len(admins) != 1 or admins[0].email:
        return False
    admins[0].email = email
    db.session.commit()
    return True
