"""Email alerts.

Uses plain SMTP from the environment (any provider works: Gmail app password,
Zoho, Brevo, Postmark, SES...), or Resend's web API when RESEND_API_KEY is set
(for hosts that block mail ports). With neither, nothing is sent and the app
works the same; new requests still show up in the admin inbox.

Mail goes out on a background thread so the visitor never waits for the mail
server. A failure is logged, never shown to the visitor.
"""
import json
import smtplib
import ssl
import threading
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from flask import current_app

RESEND_URL = "https://api.resend.com/emails"


def mail_configured(app=None):
    app = app or current_app
    service = app.config.get("RESEND_API_KEY") or app.config.get("MAIL_SERVER")
    return bool(service) and bool(app.config.get("MAIL_FROM") or app.config.get("MAIL_USERNAME"))


def _send_resend(api_key, msg):
    data = {"from": msg["From"], "to": [t.strip() for t in msg["To"].split(",")], "subject": msg["Subject"],
            "text": msg.get_content()}
    if msg["Reply-To"]:
        data["reply_to"] = msg["Reply-To"]
    req = urllib.request.Request(RESEND_URL, data=json.dumps(data).encode(), method="POST", headers={
        "Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "User-Agent": "jupira-studio"})
    try:
        with urllib.request.urlopen(req, timeout=20):
            pass
    except urllib.error.HTTPError as e:
        # Resend explains what is wrong (unverified sender, bad key...) in the body.
        raise RuntimeError(f"Resend answered {e.code}: {e.read(500).decode(errors='replace')}") from e


def _send_now(cfg, msg):
    if cfg["RESEND_API_KEY"]:
        return _send_resend(cfg["RESEND_API_KEY"], msg)
    security = cfg["MAIL_SECURITY"]
    ctx = ssl.create_default_context()
    if security == "ssl":
        server = smtplib.SMTP_SSL(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=20)
    with server:
        if security == "starttls":
            server.starttls(context=ctx)
        if cfg["MAIL_USERNAME"]:
            server.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
        server.send_message(msg)


def build_message(to, subject, body, reply_to=None, app=None):
    app = app or current_app
    sender = app.config.get("MAIL_FROM") or app.config.get("MAIL_USERNAME")
    msg = EmailMessage()
    msg["Subject"] = subject.replace("\n", " ")[:200]
    msg["From"] = formataddr(("Jupira Studio website", sender)) if "<" not in sender else sender
    msg["To"] = ", ".join(to)
    msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1].strip(">") if "@" in sender else None)
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    return msg


def send_mail(to, subject, body, reply_to=None, wait=False):
    """Send a plain-text email. Returns False when email is not set up.

    With wait=True (used by the admin "send a test email" button) errors are raised
    so the admin can see what is wrong; otherwise sending happens in the background.
    """
    app = current_app._get_current_object()
    to = [t for t in to if t]
    if not mail_configured(app) or not to:
        return False
    msg = build_message(to, subject, body, reply_to=reply_to, app=app)
    cfg = {k: app.config[k] for k in ("MAIL_SERVER", "MAIL_PORT", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_SECURITY",
                                    "RESEND_API_KEY")}
    sent = app.extensions.setdefault("sent_mail", None)  # tests may set a list here to capture mail
    if isinstance(sent, list):
        sent.append(msg)
        return True
    if wait or not app.config.get("MAIL_SEND_ASYNC", True):
        _send_now(cfg, msg)
        return True

    def run():
        try:
            _send_now(cfg, msg)
        except Exception:  # noqa: BLE001 - never break the request because of email
            app.logger.exception("Could not send email: %s", msg["Subject"])

    threading.Thread(target=run, name="mail", daemon=True).start()
    return True


def alert_recipients(settings):
    from .content import lines

    people = lines(settings.get("alert_emails", ""))
    if not people:
        people = list(current_app.config.get("MAIL_ALERT_TO") or [])
    if not people and settings.get("contact_email"):
        people = [settings["contact_email"]]
    return people


def notify_new_request(req, settings, admin_link=None):
    """Tell the studio about a new booking request."""
    contact = []
    if req.email:
        contact.append(f"Email: {req.email}")
    if req.whatsapp:
        contact.append(f"WhatsApp: {req.whatsapp}")
    parts = [
        f"New project request from {req.name}",
        "",
        *contact,
        f"Prefers: {req.contact_via}",
        "",
        f"Video type: {req.video_type}",
        f"Length: {req.length or '-'}",
        f"Deadline: {req.deadline.isoformat() if req.deadline else '-'}",
        f"Budget: {req.budget} ({req.currency})",
        "",
        "Their plan:",
        req.plan or "-",
    ]
    if req.reference_links:
        parts += ["", "References:", req.reference_links]
    if req.attachments:
        parts += ["", f"Files attached: {len(req.attachments)} (download them in the admin)"]
    if req.source:
        parts += ["", f"Came from: {req.source}"]
    if admin_link:
        parts += ["", f"Open it: {admin_link}"]
    subject = f"New request: {req.name} · {req.video_type} · {req.budget}"
    return send_mail(alert_recipients(settings), subject, "\n".join(parts), reply_to=req.email)
