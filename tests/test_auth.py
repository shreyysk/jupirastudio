"""Password sign-in, remembered devices, reset codes and the account email."""
import re
from datetime import timedelta

import pytest

from jupira import accounts
from jupira.accounts import DEVICE_COOKIE
from jupira.extensions import db, limiter
from jupira.models import AdminCode, AdminDevice, AdminUser, utcnow
from jupira.security import hash_password

from .conftest import PASSWORD, PREFIX, login, make_app

NEW = "another-long-password"


@pytest.fixture
def outbox(app):
    app.config.update(MAIL_FROM="site@example.com", RESEND_API_KEY="re_test")
    app.extensions["sent_mail"] = []
    return app.extensions["sent_mail"]


def code_in(mail):
    return re.search(r"code is (\d{6})", mail.get_content()).group(1)


def ask(client, who="boss"):
    return client.post(f"{PREFIX}/forgot", data={"username": who})


def reset(client, code, password=NEW):
    return client.post(f"{PREFIX}/reset", data={"code": code, "password": password, "repeat": password})


def signed_in(client):
    return client.get(f"{PREFIX}/").status_code == 200


def wrong(code):
    return f"{(int(code) + 1) % 10**6:06d}"


def expire(app, model):
    with app.app_context():
        model.query.update({"expires_at": utcnow() - timedelta(seconds=1)}, synchronize_session=False)
        db.session.commit()


# ---------- sign in ----------

@pytest.mark.parametrize("who", ["boss", " BOSS ", "Boss@Example.com"])
def test_sign_in_with_username_or_email(client, admin, who):
    assert client.post(f"{PREFIX}/login", data={"username": who, "password": PASSWORD}).status_code == 302
    assert signed_in(client)


def test_wrong_details_all_look_the_same(app, client, admin):
    def page(**data):
        # the CSRF token holds the time, so it can differ between two requests
        return re.sub(r'(?:value|name="csrf-token" content)="[^"]*"', "", client.post(f"{PREFIX}/login", data=data).get_data(as_text=True))
    bad_password = page(username="boss", password="wrong-password-123")
    assert bad_password == page(username="nobody", password="wrong-password-123")
    with app.app_context():
        AdminUser.query.update({"is_active_flag": False})
        db.session.commit()
    assert bad_password == page(username="boss", password=PASSWORD)
    assert not signed_in(client)


def test_account_pauses_after_wrong_passwords(app, client, admin):
    app.config["LOGIN_MAX_FAILURES"] = 3
    for _ in range(3):
        login(client, admin, password="wrong-password-123")
    assert login(client, admin).status_code == 200  # right password, still paused
    with app.app_context():
        AdminUser.query.update({"locked_until": utcnow() - timedelta(seconds=1)}, synchronize_session=False)
        db.session.commit()
    login(client, admin, password="wrong-password-123")  # the count started again
    assert login(client, admin).status_code == 302
    with app.app_context():
        assert AdminUser.query.one().failed_logins == 0


# ---------- remembered devices ----------

def drop_session(client):
    client.delete_cookie("jupira_session")


def test_remembered_device_outlives_the_session(app, client, admin):
    resp = login(client, admin, remember="y")
    header = next(h for h in resp.headers.getlist("Set-Cookie") if h.startswith(DEVICE_COOKIE))
    assert "HttpOnly" in header and "SameSite=Lax" in header and f"Path={PREFIX}" in header
    drop_session(client)
    assert signed_in(client)
    token = client.get_cookie(DEVICE_COOKIE, path=PREFIX).value
    with app.app_context():
        assert AdminDevice.query.one().token_hash != token  # only the hash is stored
    expire(app, AdminDevice)
    assert not signed_in(client)


def test_not_remembered_by_default(app, client, admin):
    login(client, admin)
    assert signed_in(client)
    drop_session(client)
    assert not signed_in(client)
    with app.app_context():
        assert AdminDevice.query.count() == 0


def test_device_can_be_removed_from_another_browser(app, admin):
    phone, laptop = app.test_client(), app.test_client()
    login(phone, admin, remember="y")
    login(laptop, admin)
    assert "Remembered devices" in laptop.get(f"{PREFIX}/account").get_data(as_text=True)
    with app.app_context():
        device_id = AdminDevice.query.one().id
    assert laptop.post(f"{PREFIX}/account/devices/{device_id}/remove").status_code == 302
    assert not signed_in(phone)
    assert signed_in(laptop)


def test_cannot_remove_another_admins_device(app, client, admin):
    with app.app_context():
        db.session.add(AdminUser(username="other", password_hash=hash_password(PASSWORD)))
        db.session.commit()
    other = app.test_client()
    login(other, {"username": "other"}, remember="y")
    with app.app_context():
        device_id = AdminDevice.query.one().id
    login(client, admin)
    client.post(f"{PREFIX}/account/devices/{device_id}/remove")
    assert signed_in(other)


def test_sign_out_forgets_only_this_device(app, admin):
    a, b = app.test_client(), app.test_client()
    login(a, admin, remember="y")
    login(b, admin, remember="y")
    token = a.get_cookie(DEVICE_COOKIE, path=PREFIX).value
    a.post(f"{PREFIX}/logout")
    a.set_cookie(DEVICE_COOKIE, token, path=PREFIX)  # a copied cookie is useless after signing out
    assert not signed_in(a) and signed_in(b)


@pytest.mark.parametrize("path,data", [
    ("/account/sign-out-everywhere", {}),
    ("/account/password", {"current_password": PASSWORD, "new_password": NEW}),
])
def test_ends_every_session_and_device(app, admin, path, data):
    a, b, c = app.test_client(), app.test_client(), app.test_client()
    login(a, admin)
    login(b, admin)
    login(c, admin, remember="y")
    assert a.post(f"{PREFIX}{path}", data=data).status_code == 302
    assert not signed_in(a) and not signed_in(b) and not signed_in(c)


def test_password_change_needs_the_current_one(app, logged_in, admin):
    resp = logged_in.post(f"{PREFIX}/account/password", data={"current_password": "nope", "new_password": NEW})
    assert "not your current password" in resp.get_data(as_text=True)
    assert login(app.test_client(), admin, password=NEW).status_code == 200


# ---------- forgot password ----------

def test_reset_with_emailed_code(app, admin, outbox):
    old, me = app.test_client(), app.test_client()
    login(old, admin)
    device = app.test_client()
    login(device, admin, remember="y")
    assert ask(me, "boss@example.com").status_code == 302
    mail = outbox.pop()
    code = code_in(mail)
    assert mail["To"] == "boss@example.com" and code not in mail["Subject"]
    assert PREFIX not in mail.get_content()  # the hidden address stays out of email
    with app.app_context():
        assert code not in AdminCode.query.one().code_hash
    assert reset(me, f"{code[:3]} {code[3:]}").status_code == 302
    assert not signed_in(old) and not signed_in(device) and not signed_in(me)
    assert login(app.test_client(), admin).status_code == 200  # the old password is gone
    assert login(app.test_client(), admin, password=NEW).status_code == 302
    assert "was changed" in outbox[0]["Subject"]


def test_reset_lifts_a_pause(app, client, admin, outbox):
    with app.app_context():
        AdminUser.query.update({"locked_until": utcnow() + timedelta(minutes=9)}, synchronize_session=False)
        db.session.commit()
    ask(client)
    reset(client, code_in(outbox[0]))
    assert login(client, admin, password=NEW).status_code == 302


def test_unknown_account_looks_the_same(app, admin, outbox):
    known, unknown = app.test_client(), app.test_client()
    a, b = ask(known), ask(unknown, "nobody@example.com")
    assert (a.status_code, a.location) == (b.status_code, b.location)
    assert len(outbox) == 1
    pages = [re.sub(r'(value|content)="[^"]*"', "", c.get(f"{PREFIX}/reset").get_data(as_text=True)) for c in (known, unknown)]
    assert pages[0] == pages[1]
    pages = [re.sub(r'(value|content)="[^"]*"', "", reset(c, wrong(code_in(outbox[0]))).get_data(as_text=True)) for c in (known, unknown)]
    assert pages[0] == pages[1] and "did not work" in pages[0]


def test_code_works_once(app, client, admin, outbox):
    ask(client)
    code = code_in(outbox[0])
    with client.session_transaction() as s:
        token = s["reset_token"]
    assert reset(client, code).status_code == 302
    with client.session_transaction() as s:
        s["reset_token"] = token
    assert reset(client, code, "a-third-long-password").status_code == 200


def test_code_expires(app, client, admin, outbox):
    ask(client)
    expire(app, AdminCode)
    assert reset(client, code_in(outbox[0])).status_code == 200


def test_code_dies_after_five_wrong_tries(client, admin, outbox):
    ask(client)
    code = code_in(outbox[0])
    for _ in range(5):
        assert reset(client, wrong(code)).status_code == 200
    assert reset(client, code).status_code == 200


def test_weak_password_does_not_cost_a_try(app, client, admin, outbox):
    ask(client)
    reset(client, code_in(outbox[0]), "short")
    with app.app_context():
        assert AdminCode.query.one().attempts == 0


def test_code_only_works_in_the_browser_that_asked(app, admin, outbox):
    me, thief = app.test_client(), app.test_client()
    ask(me)
    code = code_in(outbox[0])
    assert reset(thief, code).status_code == 302  # never asked: sent back to the start
    ask(thief, "nobody")
    assert reset(thief, code).status_code == 200
    assert reset(me, code).status_code == 302


def test_codes_per_hour_are_limited(client, admin, outbox):
    for _ in range(accounts.CODES_PER_HOUR + 2):
        assert ask(client).status_code == 302
    assert len(outbox) == accounts.CODES_PER_HOUR


def test_no_email_set_up(client, admin):
    page = client.get(f"{PREFIX}/forgot").get_data(as_text=True)
    assert "Email is not set up" in page


def test_forgot_is_rate_limited(admin):
    app = make_app(RATELIMIT_ENABLED=True, LOGIN_RATE_LIMIT="2 per minute")
    with app.app_context():
        limiter.reset()
    c = app.test_client()
    assert [ask(c).status_code for _ in range(3)][-1] == 429
    with app.app_context():
        limiter.reset()


# ---------- account email ----------

def change_email(client, email, password=PASSWORD):
    return client.post(f"{PREFIX}/account/email", data={"email": email, "email_password": password})


def email_of(app):
    with app.app_context():
        return AdminUser.query.filter_by(username="boss").one().email


def test_new_email_needs_password_and_code(app, logged_in, outbox):
    change_email(logged_in, "new@example.com", password="nope")
    assert not outbox
    assert change_email(logged_in, "New@Example.com").status_code == 302
    assert outbox[0]["To"] == "new@example.com"
    code = code_in(outbox[0])
    logged_in.post(f"{PREFIX}/account/email/confirm", data={"code": wrong(code)})
    assert email_of(app) == "boss@example.com"
    logged_in.post(f"{PREFIX}/account/email/confirm", data={"code": code})
    assert email_of(app) == "new@example.com"
    assert outbox[1]["To"] == "boss@example.com"  # the old address hears about it


def test_email_code_cannot_reset_a_password(app, logged_in, outbox):
    change_email(logged_in, "new@example.com")
    with logged_in.session_transaction() as s:
        s["reset_token"] = s["email_token"]
    assert reset(logged_in, code_in(outbox[0])).status_code == 200


def test_mail_problem_is_shown(app, logged_in, outbox, monkeypatch):
    def refuse(*a, **k):
        raise RuntimeError("Resend answered 403")
    monkeypatch.setattr(accounts, "send_mail", refuse)
    assert "Resend answered 403" in change_email(logged_in, "new@example.com").get_data(as_text=True)
    assert email_of(app) == "boss@example.com"


def test_admin_email_setting_fills_an_empty_one_only(app, admin):
    app.config["ADMIN_EMAIL"] = "Owner@Example.com"
    run = app.test_cli_runner().invoke
    run(args=["seed", "--first-run"])
    assert email_of(app) == "boss@example.com"
    with app.app_context():
        AdminUser.query.update({"email": None})
        db.session.commit()
    run(args=["seed", "--first-run"])
    assert email_of(app) == "owner@example.com"


def test_cli_accounts(app):
    run = app.test_cli_runner().invoke
    made = run(args=["create-admin", "--username", "cli", "--email", "cli@example.com", "--password-stdin"], input=PASSWORD + "\n")
    assert made.exit_code == 0, made.output
    assert run(args=["set-email", "cli", "Other@Example.com"]).exit_code == 0
    assert run(args=["set-email", "cli", "nope"]).exit_code != 0
    assert login(app.test_client(), {"username": "other@example.com"}).status_code == 302
