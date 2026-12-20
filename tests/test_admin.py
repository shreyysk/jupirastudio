import pyotp

from jupira.config import normalize_prefix
from jupira.extensions import limiter
from jupira.models import Work

from .conftest import PREFIX, login, make_app


def test_admin_is_hidden(client):
    assert client.get("/admin").status_code == 404
    assert client.get("/admin/login").status_code == 404
    # Dashboard pages answer 404 (not a redirect) until signed in.
    assert client.get(f"{PREFIX}/").status_code == 404
    assert client.get(f"{PREFIX}/works/").status_code == 404
    resp = client.get(f"{PREFIX}/login")
    assert resp.status_code == 200
    assert resp.headers["Cache-Control"] == "no-store"
    assert PREFIX not in client.get("/").get_data(as_text=True)


def test_prefix_rules():
    assert normalize_prefix("door-123/") == "/door-123"
    assert normalize_prefix("/admin") is None
    assert normalize_prefix("") is None
    assert normalize_prefix("/bad prefix") is None


def test_admin_off_without_prefix():
    app = make_app(ADMIN_URL_PREFIX=None)
    assert app.test_client().get(f"{PREFIX}/login").status_code == 404


def test_login_needs_password_and_code(client, admin):
    assert login(client, admin, password="wrong-password-123").status_code == 200
    assert login(client, admin, code="000000").status_code == 200
    assert client.get(f"{PREFIX}/").status_code == 404
    resp = login(client, admin)
    assert resp.status_code == 302
    assert client.get(f"{PREFIX}/").status_code == 200


def test_code_cannot_be_reused(app, admin):
    code = pyotp.TOTP(admin["secret"]).now()
    c1, c2 = app.test_client(), app.test_client()
    assert login(c1, admin, code=code).status_code == 302
    assert login(c2, admin, code=code).status_code == 200  # replay refused


def test_session_cookie_settings(app):
    assert app.config["SESSION_COOKIE_HTTPONLY"]
    assert app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() <= 3600


def test_crud_work_shows_on_site(app, logged_in):
    resp = logged_in.post(f"{PREFIX}/works/new", data={
        "title": "Brand New Film", "client_name": "Acme", "category": "AI Films", "duration": "1:00",
        "preview_url": "", "video_url": "https://cdn.example.com/film.mp4", "poster_url": "",
        "sort_order": "0", "is_published": "y"})
    assert resp.status_code == 302
    assert "Brand New Film" in logged_in.get("/").get_data(as_text=True)
    with app.app_context():
        work = Work.query.filter_by(title="Brand New Film").one()
        wid = work.id
    assert logged_in.post(f"{PREFIX}/works/{wid}/delete").status_code == 302
    assert "Brand New Film" not in logged_in.get("/").get_data(as_text=True)


def test_work_rejects_unsafe_links(logged_in):
    resp = logged_in.post(f"{PREFIX}/works/new", data={
        "title": "X", "category": "Ads", "video_url": "javascript:alert(1)", "sort_order": "0"})
    assert resp.status_code == 200
    assert "https://" in resp.get_data(as_text=True)


def test_edit_page_text(logged_in):
    data = {}
    from jupira.content import SETTINGS
    for s in SETTINGS:
        data[s.key] = s.default
    data["hero_sub"] = "Freshly edited line"
    assert logged_in.post(f"{PREFIX}/text", data=data).status_code == 302
    assert "Freshly edited line" in logged_in.get("/").get_data(as_text=True)


def test_logout(logged_in):
    assert logged_in.post(f"{PREFIX}/logout").status_code == 302
    assert logged_in.get(f"{PREFIX}/").status_code == 404


def test_csrf_is_enforced():
    app = make_app(WTF_CSRF_ENABLED=True)
    c = app.test_client()
    assert c.post(f"{PREFIX}/login", data={"username": "a", "password": "b", "code": "123456"}).status_code == 400
    assert c.post("/book", json={"name": "x"}).status_code == 400


def test_login_is_rate_limited(admin):
    app = make_app(RATELIMIT_ENABLED=True, LOGIN_RATE_LIMIT="3 per minute")
    with app.app_context():
        limiter.reset()
    c = app.test_client()
    codes = [c.post(f"{PREFIX}/login", data={"username": "x", "password": "y", "code": "123456"}).status_code
             for _ in range(4)]
    assert codes[-1] == 429
    with app.app_context():
        limiter.reset()
