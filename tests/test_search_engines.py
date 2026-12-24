"""Ownership codes for Google and Bing, and the message to IndexNow after a publish."""
from jupira.extensions import db


def test_ownership_codes(app, client):
    from jupira.content import save_setting
    from jupira.site import publish
    html = client.get("/").get_data(as_text=True)
    assert "google-site-verification" not in html and "msvalidate.01" not in html
    with app.app_context():
        save_setting("google_code", '<meta name="google-site-verification" content="abc_DEF-123456" />')
        save_setting("bing_code", "0123456789ABCDEF")
        db.session.commit()
        publish("codes")
    html = client.get("/").get_data(as_text=True)
    assert '<meta name="google-site-verification" content="abc_DEF-123456">' in html
    assert '<meta name="msvalidate.01" content="0123456789ABCDEF">' in html


def test_ownership_code_must_look_like_one():
    from jupira.public.routes import verify_code
    assert verify_code("") is None and verify_code(None) is None
    assert verify_code('"><script>alert(1)</script>') is None


def test_search_engines_hear_about_changed_pages_only(tmp_path):
    import importlib.util
    from pathlib import Path

    from jupira.static_export import INDEXNOW_KEY
    path = Path(__file__).parent.parent / "scripts" / "tell_search_engines.py"
    spec = importlib.util.spec_from_file_location("tell_search_engines", path)
    tell = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tell)
    base = "https://jupira.example"
    urls = [base + p for p in ("/", "/work/", "/work/film", "/reels", "/reels/ads")]
    (tmp_path / "sitemap.xml").write_text("".join(f"<url><loc>{u}</loc></url>" for u in urls))
    assert tell.find_key(str(tmp_path)) is None
    (tmp_path / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY)
    assert tell.find_key(str(tmp_path)) == INDEXNOW_KEY
    changed = {"index.html", "work/index.html", "reels/ads.html", "reels/3d.html", "static/css/site.css"}
    assert tell.changed_urls(str(tmp_path), changed, INDEXNOW_KEY) == [urls[0], urls[1], urls[4]]
    assert tell.changed_urls(str(tmp_path), {f"{INDEXNOW_KEY}.txt"}, INDEXNOW_KEY) == urls
