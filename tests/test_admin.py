import re
from html import unescape

from jupira.config import normalize_prefix
from jupira.content import FIXED
from jupira.extensions import db, limiter
from jupira.models import Client, Work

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


def _fields(client, page):
    """What the browser would send back for a text page: every field with its current text."""
    html = client.get(f"{PREFIX}/{page}").get_data(as_text=True)
    out = {m[0]: unescape(m[1]) for m in re.findall(r'<textarea[^>]* name="([^"]+)"[^>]*>(.*?)</textarea>', html, re.S)}
    out |= {m[0]: unescape(m[1]) for m in re.findall(r'<input id="[^"]*" name="([^"]+)" value="([^"]*)"', html)}
    return out


def test_menu_only_has_the_essentials(app, logged_in):
    home = logged_in.get(f"{PREFIX}/").get_data(as_text=True)
    nav = home[home.index("<nav"):home.index("</nav>")]
    assert re.findall(r">([A-Z][a-z ]+)</a>", nav) == ["Overview", "Work", "Reviews", "Page text", "Contact", "Bookings"]
    for page in ("works/", "works/new", "works/1/edit", "reviews/", "text", "contact", "requests/", "files/", "account",
                 "versions", "backup", "preview"):
        assert logged_in.get(f"{PREFIX}/{page}").status_code == 200, page
    for page in ("layout", "stats", "clients/", "steps/", "clients/new", "steps/1/edit"):
        assert logged_in.get(f"{PREFIX}/{page}", follow_redirects=True).status_code == 404, page


def test_edit_page_text(app, logged_in):
    data = _fields(logged_in, "text")
    assert not set(data) & set(FIXED) and "contact_email" not in data
    data["hero_sub"] = "Freshly edited line"
    data["step_1_title"] = "Tell us"
    assert logged_in.post(f"{PREFIX}/text", data=data).status_code == 302
    html = logged_in.get("/").get_data(as_text=True)
    assert "Freshly edited line" in html and "<h4>Tell us</h4>" in html
    assert "needs a name" in logged_in.post(f"{PREFIX}/text", data={**data, "step_1_title": ""}).get_data(as_text=True)


def test_client_names_are_page_text(app, logged_in):
    with app.app_context():
        Client.query.filter_by(name="Dremkin").one().logo_url = "https://cdn.example.com/d.png"
        db.session.commit()
    data = _fields(logged_in, "text")
    assert data["client_names"].split("\n") == ["Surili Didi", "Star Systems", "Dremkin"]
    logged_in.post(f"{PREFIX}/text", data={**data, "client_names": "New Studio\nStar Systems"})
    html = logged_in.get("/").get_data(as_text=True)
    assert html.index("New Studio") < html.index("<span>Star Systems") and "Surili Didi" not in html
    # A name that was taken out comes back with its logo.
    logged_in.post(f"{PREFIX}/text", data={**data, "client_names": "Dremkin"})
    assert "https://cdn.example.com/d.png" in logged_in.get("/").get_data(as_text=True)
    with app.app_context():
        assert Client.query.count() == 4


def test_contact_page(logged_in):
    data = _fields(logged_in, "contact")
    assert set(data) == {"contact_email", "whatsapp_number", "youtube_url", "instagram_url", "linkedin_url", "alert_emails"}
    data["whatsapp_number"] = "919876543210"
    assert logged_in.post(f"{PREFIX}/contact", data=data).status_code == 302
    html = logged_in.get("/").get_data(as_text=True)
    assert "https://wa.me/919876543210" in html and "If you can dream it," in html  # page text is untouched
    for bad in ({"contact_email": "nope"}, {"youtube_url": "http://x"}, {"alert_emails": "a@example.com\nnope"}):
        assert "Some fields need a fix" in logged_in.post(f"{PREFIX}/contact", data={**data, **bad}).get_data(as_text=True)


def test_logout(logged_in):
    assert logged_in.post(f"{PREFIX}/logout").status_code == 302
    assert logged_in.get(f"{PREFIX}/").status_code == 404


def test_csrf_is_enforced():
    app = make_app(WTF_CSRF_ENABLED=True)
    c = app.test_client()
    assert c.post(f"{PREFIX}/login", data={"username": "a", "password": "b"}).status_code == 400
    assert c.post("/book", json={"name": "x"}).status_code == 400


def test_login_is_rate_limited(admin):
    app = make_app(RATELIMIT_ENABLED=True, LOGIN_RATE_LIMIT="3 per minute")
    with app.app_context():
        limiter.reset()
    c = app.test_client()
    codes = [c.post(f"{PREFIX}/login", data={"username": "x", "password": "y"}).status_code
             for _ in range(4)]
    assert codes[-1] == 429
    with app.app_context():
        limiter.reset()
