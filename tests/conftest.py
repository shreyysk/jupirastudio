import pyotp
import pytest

from jupira import create_app
from jupira.config import TestConfig
from jupira.content import seed_starter_content
from jupira.extensions import db
from jupira.models import AdminUser
from jupira.security import hash_password, new_totp_secret

PASSWORD = "a-very-long-test-password"
PREFIX = TestConfig.ADMIN_URL_PREFIX


def make_app(**overrides):
    cfg = type("Cfg", (TestConfig,), overrides)
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
        seed_starter_content()
    return app


@pytest.fixture
def app(tmp_path):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "uploads"))
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin(app):
    with app.app_context():
        user = AdminUser(username="boss", password_hash=hash_password(PASSWORD), totp_secret=new_totp_secret())
        db.session.add(user)
        db.session.commit()
        return {"username": "boss", "secret": user.totp_secret}


def login(client, admin, code=None, password=PASSWORD):
    code = code or pyotp.TOTP(admin["secret"]).now()
    return client.post(f"{PREFIX}/login", data={"username": admin["username"], "password": password, "code": code})


@pytest.fixture
def logged_in(client, admin):
    resp = login(client, admin)
    assert resp.status_code == 302
    return client
