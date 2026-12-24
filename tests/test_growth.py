import io
import json
from datetime import date, timedelta

from .conftest import PREFIX, make_app

from jupira.extensions import db
from jupira.models import BookingAttachment, BookingRequest, PageView, SiteEvent

def _with_case_study(app):
    from jupira.models import Work
    from jupira.site import publish
    with app.app_context():
        w = Work.query.order_by(Work.sort_order).first()
        w.has_case_study = True
        w.summary = "Letters in the rain."
        db.session.commit()
        publish("case")
        return w.slug


UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile Safari"}


def _payload(**over):
    data = {"name": "Asha Rao", "email": "asha@example.com", "whatsapp": "+91 98765 43210", "contact_via": "WhatsApp",
            "video_type": "Song", "plan": "A music video", "currency": "INR", "budget": "₹25k – 50k",
            "source": "instagram", "landing": "/"}
    data.update(over)
    return data


def _multipart(files, **over):
    data = {"payload": json.dumps(_payload(**over))}
    data["files"] = [(io.BytesIO(body), name) for name, body in files]
    return data


# ---------- booking files and email ----------

def test_booking_with_files_is_saved_privately(app, client):
    resp = client.post("/book", data=_multipart([("brief.pdf", b"%PDF-1.4 hi"), ("ref.jpg", b"\xff\xd8\xff")]),
                       content_type="multipart/form-data")
    assert resp.status_code == 200, resp.get_json()
    with app.app_context():
        req = BookingRequest.query.one()
        assert [a.original_name for a in req.attachments] == ["brief.pdf", "ref.jpg"]
        assert req.source == "instagram"
        key = req.attachments[0].key
        assert key.startswith("booking/")
    # Not reachable from the public media route.
    assert client.get(f"/media/{key}").status_code == 404


def test_booking_rejects_bad_files(app, client):
    resp = client.post("/book", data=_multipart([("evil.exe", b"MZ")]), content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "not a file type" in resp.get_json()["error"]
    many = [(f"f{i}.txt", b"x") for i in range(6)]
    assert client.post("/book", data=_multipart(many), content_type="multipart/form-data").status_code == 400
    with app.app_context():
        assert BookingRequest.query.count() == 0


def test_booking_file_size_limit(tmp_path):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), BOOKING_MAX_FILE_MB=1)
    c = app.test_client()
    resp = c.post("/book", data=_multipart([("big.zip", b"x" * (1024 * 1024 + 10))]), content_type="multipart/form-data")
    assert resp.status_code == 400
    with app.app_context():
        assert BookingRequest.query.count() == 0 and BookingAttachment.query.count() == 0
    assert not list((tmp_path / "u").rglob("*.zip"))


def test_booking_sends_email_alert(tmp_path):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), MAIL_SERVER="smtp.example.com", MAIL_FROM="site@example.com",
                   MAIL_ALERT_TO=["studio@example.com"])
    app.extensions["sent_mail"] = []
    resp = app.test_client().post("/book", json=_payload())
    assert resp.status_code == 200
    (msg,) = app.extensions["sent_mail"]
    assert msg["To"] == "studio@example.com"
    assert msg["Reply-To"] == "asha@example.com"
    assert "Asha Rao" in msg["Subject"]
    assert "A music video" in msg.get_content()


def test_no_email_when_not_configured(app, client):
    app.extensions["sent_mail"] = []
    assert client.post("/book", json=_payload()).status_code == 200
    assert app.extensions["sent_mail"] == []


# ---------- SEO ----------

def test_share_cards_and_canonical(client):
    html = client.get("/").get_data(as_text=True)
    assert '<link rel="canonical" href="http://localhost/">' in html
    assert 'property="og:title"' in html and 'name="twitter:card"' in html
    assert 'application/ld+json' in html and '"ProfessionalService"' in html
    assert 'name="robots"' not in html


def test_case_study_has_its_own_card(app, client):
    slug = _with_case_study(app)
    page = client.get(f"/work/{slug}").get_data(as_text=True)
    assert 'property="og:type" content="article"' in page
    assert '"CreativeWork"' in page


def test_robots_and_sitemap_hide_admin(app, client):
    slug = _with_case_study(app)
    robots = client.get("/robots.txt").get_data(as_text=True)
    assert "Sitemap: http://localhost/sitemap.xml" in robots
    assert PREFIX not in robots
    sm = client.get("/sitemap.xml")
    assert sm.mimetype == "application/xml"
    body = sm.get_data(as_text=True)
    assert "<loc>http://localhost/</loc>" in body and f"/work/{slug}" in body
    assert PREFIX not in body


def test_search_engines_off(app, client, logged_in):
    from jupira.content import save_setting
    from jupira.site import publish
    with app.app_context():
        save_setting("search_engines", "no")
        save_setting("site_url", "https://jupira.example")
        db.session.commit()
        publish("hide")
    assert "Disallow: /" in client.get("/robots.txt").get_data(as_text=True)
    html = client.get("/").get_data(as_text=True)
    assert '<meta name="robots" content="noindex">' in html
    assert 'href="https://jupira.example/"' in html


# ---------- analytics ----------

def test_page_views_are_counted_without_ip(app, client):
    client.get("/?utm_source=Instagram", headers={**UA, "Referer": "https://www.google.com/search"})
    client.get("/", headers={"User-Agent": "Googlebot/2.1"})
    client.get("/", headers={**UA, "DNT": "1"})
    client.get("/robots.txt", headers=UA)
    with app.app_context():
        (pv,) = PageView.query.all()
        assert pv.referrer == "google.com" and pv.utm_source == "instagram" and pv.device == "mobile"
        assert "127.0.0.1" not in pv.visitor and len(pv.visitor) == 32


def test_admin_pages_are_not_counted(app, logged_in):
    logged_in.get(f"{PREFIX}/", headers=UA)
    logged_in.get(f"{PREFIX}/preview/site", headers=UA)
    with app.app_context():
        assert PageView.query.count() == 0


def test_event_beacon_only_counts_real_works(app, client):
    with app.app_context():
        from jupira.site import live_snapshot
        title = live_snapshot()["works"][0]["title"]
    ok = client.post("/e", data=json.dumps({"k": "play", "l": title}), content_type="text/plain", headers=UA)
    junk = client.post("/e", data=json.dumps({"k": "play", "l": "spam spam"}), content_type="text/plain", headers=UA)
    bad = client.post("/e", data="not json", content_type="text/plain", headers=UA)
    assert ok.status_code == junk.status_code == bad.status_code == 204
    with app.app_context():
        assert [(e.kind, e.label) for e in SiteEvent.query.all()] == [("play", title)]


def test_stats_page(app, client, logged_in):
    client.get("/", headers=UA)
    client.post("/book", json=_payload(), headers=UA)
    html = logged_in.get(f"{PREFIX}/stats?days=7").get_data(as_text=True)
    assert "Visitor stats" in html and "instagram" in html
    assert logged_in.post(f"{PREFIX}/stats/clear").status_code == 302
    with app.app_context():
        assert PageView.query.count() == 0


def test_prune_old_stats(app):
    from jupira.analytics import prune
    with app.app_context():
        db.session.add(PageView(day=date.today() - timedelta(days=500), path="/", visitor="x" * 32))
        db.session.add(PageView(day=date.today(), path="/", visitor="y" * 32))
        db.session.commit()
        assert prune(400) == 1
        assert PageView.query.count() == 1


# ---------- leads inbox ----------

def _make_request(app, **over):
    with app.app_context():
        r = BookingRequest(name=over.get("name", "Ravi"), email="ravi@example.com", whatsapp="+91 99999 11111",
                           contact_via="WhatsApp", video_type="Ad", plan=over.get("plan", "Launch ad"), currency="INR",
                           budget="₹25k – 50k", follow_up_on=over.get("follow_up_on"))
        db.session.add(r)
        db.session.commit()
        return r.id


def test_inbox_unread_search_and_status(app, logged_in):
    a = _make_request(app, name="Ravi", plan="Launch ad")
    _make_request(app, name="Meera", plan="Wedding song")
    page = logged_in.get(f"{PREFIX}/requests/").get_data(as_text=True)
    assert 'class="badge"' in page and ">2<" in page
    found = logged_in.get(f"{PREFIX}/requests/?q=wedding").get_data(as_text=True)
    assert "Meera" in found and "Ravi" not in found
    view = logged_in.get(f"{PREFIX}/requests/{a}").get_data(as_text=True)
    assert "https://wa.me/919999911111?text=" in view and "mailto:ravi@example.com?subject=" in view
    with app.app_context():
        assert db.session.get(BookingRequest, a).read_at is not None
    unread = logged_in.get(f"{PREFIX}/requests/?view=unread").get_data(as_text=True)
    assert "Meera" in unread and ">Ravi<" not in unread
    logged_in.post(f"{PREFIX}/requests/{a}/status", data={"status": "won"})
    with app.app_context():
        assert db.session.get(BookingRequest, a).status == "won"
    assert logged_in.post(f"{PREFIX}/requests/{a}/status", data={"status": "nope"}).status_code == 400


def test_follow_up_date(app, logged_in):
    a = _make_request(app, follow_up_on=date.today() - timedelta(days=1))
    page = logged_in.get(f"{PREFIX}/requests/?view=follow").get_data(as_text=True)
    assert "Ravi" in page
    assert "Follow up today" in logged_in.get(f"{PREFIX}/").get_data(as_text=True)
    logged_in.post(f"{PREFIX}/requests/{a}", data={"status": "contacted", "notes": "called",
                                                   "follow_up_on": (date.today() + timedelta(days=3)).isoformat()})
    with app.app_context():
        assert db.session.get(BookingRequest, a).follow_up_on == date.today() + timedelta(days=3)


def test_csv_export_blocks_formulas(app, logged_in):
    _make_request(app, name="=HYPERLINK(\"http://x\")")
    resp = logged_in.get(f"{PREFIX}/requests/export.csv")
    assert resp.mimetype == "text/csv"
    body = resp.get_data(as_text=True)
    assert "'=HYPERLINK" in body and "created_at" in body


def test_attachment_download_and_delete(app, client, logged_in):
    client.post("/book", data=_multipart([("brief.pdf", b"%PDF-1.4 hi")]), content_type="multipart/form-data")
    with app.app_context():
        req = BookingRequest.query.one()
        rid, att = req.id, req.attachments[0]
        aid, key = att.id, att.key
        from jupira.storage import get_storage
        path = get_storage().path(key)
    resp = logged_in.get(f"{PREFIX}/requests/{rid}/files/{aid}")
    assert resp.status_code == 200 and "attachment" in resp.headers["Content-Disposition"]
    assert resp.data == b"%PDF-1.4 hi"
    assert logged_in.get(f"{PREFIX}/requests/{rid + 1}/files/{aid}").status_code == 404
    logged_in.post(f"{PREFIX}/requests/{rid}/delete")
    import os
    assert not os.path.exists(path)


def test_attachment_needs_login(app, client):
    client.post("/book", data=_multipart([("brief.pdf", b"%PDF")]), content_type="multipart/form-data")
    assert client.get(f"{PREFIX}/requests/1/files/1").status_code == 404


def test_email_test_button_without_setup(logged_in):
    resp = logged_in.post(f"{PREFIX}/email-test", follow_redirects=True)
    assert "Email is not set up" in resp.get_data(as_text=True)


def test_backup_keeps_request_files(app, client, logged_in):
    client.post("/book", data=_multipart([("brief.pdf", b"%PDF-1.4 hi")]), content_type="multipart/form-data")
    zbytes = logged_in.get(f"{PREFIX}/backup/download?files=1").data
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    reqs = json.loads(z.read("requests.json"))
    key = reqs[0]["attachments"][0]["key"]
    assert "uploads/" + key in z.namelist()
    with app.app_context():
        from jupira.admin.leads import delete_request
        delete_request(BookingRequest.query.one())
        db.session.commit()
    logged_in.post(f"{PREFIX}/backup/restore", data={"backup": (io.BytesIO(zbytes), "b.zip"), "parts": ["requests"]},
                   content_type="multipart/form-data")
    with app.app_context():
        req = BookingRequest.query.one()
        assert req.attachments[0].key == key


# ---------- static copy for Netlify ----------

def test_export_static_site(tmp_path):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), PUBLIC_API_URL="https://api.jupira.example",
                   SITE_URL="https://jupira.example")
    with app.app_context():
        from jupira.site import publish
        from jupira.static_export import FAVICONS, INDEXNOW_KEY, ExportError, export_to_folder
        try:
            export_to_folder(str(tmp_path / "x"))
            raise AssertionError("should need a published version")
        except ExportError:
            pass
        publish("go")
        slug = _with_case_study(app)
        out = tmp_path / "site"
        summary = export_to_folder(str(out))
    assert summary["pages"] >= 5
    home = (out / "index.html").read_text()
    assert 'action="https://api.jupira.example/book"' in home
    assert '<meta name="jupira-api" content="https://api.jupira.example">' in home
    assert "csrf-token" not in home
    assert (out / "work" / f"{slug}.html").exists() and (out / "reels" / "songs.html").exists()
    assert (out / "static" / "css" / "site.css").exists() and (out / "404.html").exists()
    assert "https://api.jupira.example" in (out / "netlify.toml").read_text()
    vercel = json.loads((out / "vercel.json").read_text())
    assert vercel["cleanUrls"] is True
    everywhere = {h["key"]: h["value"] for h in vercel["headers"][0]["headers"]}
    assert vercel["headers"][0]["source"] == "/(.*)" and everywhere["X-Frame-Options"] == "DENY"
    assert "connect-src 'self' https://api.jupira.example;" in everywhere["Content-Security-Policy"]
    assert "https://jupira.example/sitemap.xml" in (out / "robots.txt").read_text()
    assert (out / f"{INDEXNOW_KEY}.txt").read_text() == INDEXNOW_KEY
    for name, source in FAVICONS.items():
        assert (out / name).read_bytes() == (out / "static" / source).read_bytes()
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in {".html", ".txt", ".xml", ".toml"}:
            assert PREFIX not in f.read_text(), f
    with app.app_context():
        assert PageView.query.count() == 0  # exporting is not a visit
    # Refuses to wipe a folder it did not make.
    other = tmp_path / "mine"
    other.mkdir()
    (other / "keep.txt").write_text("x")
    with app.app_context():
        try:
            export_to_folder(str(other))
            raise AssertionError("should refuse")
        except ExportError:
            pass
    assert (other / "keep.txt").exists()


def test_cross_origin_booking_from_static_site(tmp_path):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), WTF_CSRF_ENABLED=True, SITE_URL="https://jupira.example")
    c = app.test_client()
    pre = c.open("/book", method="OPTIONS", headers={"Origin": "https://jupira.example"})
    assert pre.headers.get("Access-Control-Allow-Origin") == "https://jupira.example"
    ok = c.post("/book", data=_multipart([]), content_type="multipart/form-data",
                headers={"Origin": "https://jupira.example"})
    assert ok.status_code == 200 and ok.headers["Access-Control-Allow-Origin"] == "https://jupira.example"
    # Any other site still needs the CSRF token.
    bad = c.post("/book", data=_multipart([]), content_type="multipart/form-data", headers={"Origin": "https://evil.example"})
    assert bad.status_code == 400 and "Access-Control-Allow-Origin" not in bad.headers
    pv = c.post("/e", data=json.dumps({"k": "pv", "l": "/work/", "r": "instagram.com"}), content_type="text/plain",
                headers={**UA, "Origin": "https://jupira.example"})
    assert pv.status_code == 204
    c.post("/e", data=json.dumps({"k": "pv", "l": "/../admin"}), content_type="text/plain",
           headers={**UA, "Origin": "https://jupira.example"})
    with app.app_context():
        assert [(p.path, p.referrer) for p in PageView.query.all()] == [("/work/", "instagram.com")]


def test_search_pages_have_their_own_words(client):
    home = client.get("/").get_data(as_text=True)
    assert '"WebSite"' in home and '"Worldwide"' in home and "img/share.png" in home and 'rel="icon"' in home
    seen = set()
    for path in ("/reels", "/reels/songs", "/reels/micro-dramas", "/reels/ads", "/reels/3d", "/reels/ai-films", "/reels/others"):
        page = client.get(path).get_data(as_text=True)
        title = page.split("<title>")[1].split("</title>")[0]
        desc = page.split('name="description" content="')[1].split('"')[0]
        seen.add((title, desc))
        assert f'rel="canonical" href="http://localhost{path}"' in page
        assert f"<loc>http://localhost{path}</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
    assert len(seen) == 7
    # the ?cat= form of a category page points search engines at the clean address
    assert 'href="http://localhost/reels/songs">' in client.get("/reels?cat=Songs").get_data(as_text=True)


def test_empty_category_stays_out_of_search(app, client):
    from jupira.models import Work
    from jupira.site import publish
    with app.app_context():
        Work.query.filter_by(category="3D").delete()
        db.session.commit()
        publish("no 3d")
    assert 'content="noindex"' in client.get("/reels/3d").get_data(as_text=True)
    assert "/reels/3d<" not in client.get("/sitemap.xml").get_data(as_text=True)


def _jsonld(page):
    return json.loads(page.split('application/ld+json">')[1].split("</script>")[0])["@graph"]


def test_category_pages_describe_themselves_and_their_films(app, client):
    from datetime import datetime, timezone

    from jupira.models import MediaFile, Work
    from jupira.site import publish
    with app.app_context():
        Work.query.filter_by(category="Ads").update({"is_published": False})
        w = Work.query.filter_by(category="Ads").first()
        w.is_published, w.title, w.duration = True, "Star Systems", "1:27"
        w.video_key, w.poster_url = "video/2026/12/a.mp4", "https://cdn.example/a.jpg"
        db.session.add(MediaFile(key=w.video_key, original_name="a.mp4", kind="video", content_type="video/mp4",
                                 created_at=datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)))
        db.session.commit()
        publish("film")
    page = client.get("/reels/ads").get_data(as_text=True)
    assert "<h1>Video ads</h1>" in page and "for brands and founders" in page.split("</head>")[1]
    crumbs, video = _jsonld(page)
    assert [i["name"] for i in crumbs["itemListElement"]] == ["Jupira Studio", "Our work", "Video ads"]
    assert video["@type"] == "VideoObject" and video["name"] == "Star Systems" and video["duration"] == "PT1M27S"
    assert video["contentUrl"].startswith("http://localhost/") and video["thumbnailUrl"] == "https://cdn.example/a.jpg"
    assert video["uploadDate"] == "2026-12-23T09:00:00+00:00"
    # films without a file or a cover are not announced, and the page of all films leaves that to the category pages
    assert [x["@type"] for x in _jsonld(client.get("/reels/songs").get_data(as_text=True))] == ["BreadcrumbList"]
    assert [x["@type"] for x in _jsonld(client.get("/reels").get_data(as_text=True))] == ["BreadcrumbList"]


def test_homepage_links_to_the_work_pages(app, client):
    from jupira.models import Work
    from jupira.site import publish
    with app.app_context():
        Work.query.filter_by(category="3D").delete()
        db.session.commit()
        publish("no 3d")
    html = client.get("/").get_data(as_text=True)
    assert 'href="/reels/songs"' in html and 'href="/reels"' in html and "Bangalore, India" in html.split("</head>")[1]
    assert 'href="/reels/3d"' not in html


def test_no_dead_contact_links(app, client):
    from jupira.content import save_setting
    from jupira.site import publish
    html = client.get("/").get_data(as_text=True)
    assert "WhatsApp us" not in html and ">Instagram</a>" not in html
    with app.app_context():
        save_setting("whatsapp_number", "+91 98765 43210")
        save_setting("instagram_url", "https://instagram.com/example")
        db.session.commit()
        publish("contacts")
    html = client.get("/").get_data(as_text=True)
    assert html.count("https://wa.me/919876543210") >= 2
    assert '<a href="https://instagram.com/example" target="_blank" rel="noopener">Instagram</a>' in html
