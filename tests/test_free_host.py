"""Things needed on a free host: no shell, no mail ports."""
import json
import re

import pyotp

from .conftest import PREFIX, make_app

from jupira.models import AdminUser, Work

GOOD = {"username": "Boss", "password": "a-long-enough-password", "repeat": "a-long-enough-password"}


def test_first_admin_page(tmp_path):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), ADMIN_SETUP=True)
    client = app.test_client()
    page = client.get(f"{PREFIX}/setup").get_data(as_text=True)
    assert "data:image/svg+xml;base64," in page
    secret = re.search(r"<code>([A-Z2-7]{32})</code>", page).group(1)
    code = pyotp.TOTP(secret).now()
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    assert client.post(f"{PREFIX}/setup", data={**GOOD, "code": wrong}).status_code == 200
    assert client.post(f"{PREFIX}/setup", data={**GOOD, "repeat": "other", "code": code}).status_code == 200
    with app.app_context():
        assert AdminUser.query.count() == 0
    assert client.post(f"{PREFIX}/setup", data={**GOOD, "code": code}).status_code == 302
    login = client.post(f"{PREFIX}/login", data={"username": "boss", "password": GOOD["password"], "code": code})
    assert login.status_code == 302
    # Closed for good once an admin exists.
    other = app.test_client()
    assert other.get(f"{PREFIX}/setup").status_code == 404
    assert other.post(f"{PREFIX}/setup", data={**GOOD, "code": code}).status_code == 404


def test_first_admin_page_is_off_by_default(client):
    assert client.get(f"{PREFIX}/setup").status_code == 404


def test_seed_first_run_never_brings_samples_back(app):
    from jupira.extensions import db
    run = app.test_cli_runner().invoke
    assert run(args=["publish"]).exit_code == 0
    with app.app_context():
        Work.query.delete()
        db.session.commit()
    assert "not added" in run(args=["seed", "--first-run"]).output
    with app.app_context():
        assert Work.query.count() == 0


def test_resend_api(tmp_path, monkeypatch):
    from jupira import mailer
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), RESEND_API_KEY="re_test", MAIL_FROM="site@example.com")
    calls = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(req, timeout):
        calls.append(req)
        return Answer()

    monkeypatch.setattr(mailer.urllib.request, "urlopen", fake)
    with app.app_context():
        assert mailer.send_mail(["a@example.com", "b@example.com"], "Hi", "Namaste ✓", reply_to="c@example.com", wait=True)
    req = calls[0]
    body = json.loads(req.data)
    assert req.full_url == "https://api.resend.com/emails" and req.get_header("Authorization") == "Bearer re_test"
    assert body["to"] == ["a@example.com", "b@example.com"] and body["reply_to"] == "c@example.com"
    assert body["text"].strip() == "Namaste ✓" and "site@example.com" in body["from"]
