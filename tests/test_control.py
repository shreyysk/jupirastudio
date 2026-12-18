import io
import json
import zipfile

from jupira.extensions import db
from jupira.models import BookingRequest, SiteVersion, Work

from .conftest import PREFIX


def _rename_first_work(app, title):
    with app.app_context():
        w = Work.query.order_by(Work.sort_order).first()
        w.title = title
        db.session.commit()


def test_draft_is_hidden_until_published(app, logged_in):
    assert logged_in.post(f"{PREFIX}/publish", data={"note": "first"}).status_code == 302
    _rename_first_work(app, "Secret Draft Title")
    assert "Secret Draft Title" not in logged_in.get("/").get_data(as_text=True)
    # ...but the preview shows it, and the admin knows there are changes.
    prev = logged_in.get(f"{PREFIX}/preview/site")
    assert "Secret Draft Title" in prev.get_data(as_text=True)
    assert "frame-ancestors 'self'" in prev.headers["Content-Security-Policy"]
    assert "not live yet" in logged_in.get(f"{PREFIX}/").get_data(as_text=True)
    logged_in.post(f"{PREFIX}/publish", data={"note": "second"})
    assert "Secret Draft Title" in logged_in.get("/").get_data(as_text=True)
    assert "Everything you see here is live" in logged_in.get(f"{PREFIX}/").get_data(as_text=True)


def test_preview_needs_login(client):
    assert client.get(f"{PREFIX}/preview/site").status_code == 404


def test_history_make_live_and_copy_to_draft(app, logged_in):
    logged_in.post(f"{PREFIX}/publish", data={"note": "v1"})
    _rename_first_work(app, "Second Title")
    logged_in.post(f"{PREFIX}/publish", data={"note": "v2"})
    with app.app_context():
        v1 = SiteVersion.query.filter_by(note="v1").one().id
    logged_in.post(f"{PREFIX}/versions/{v1}/publish")
    assert "Second Title" not in logged_in.get("/").get_data(as_text=True)
    with app.app_context():
        assert Work.query.order_by(Work.sort_order).first().title == "Second Title"  # draft untouched
    logged_in.post(f"{PREFIX}/versions/{v1}/restore")
    with app.app_context():
        assert Work.query.order_by(Work.sort_order).first().title == "Monsoon Letters"


def test_discard_draft(app, logged_in):
    logged_in.post(f"{PREFIX}/publish")
    _rename_first_work(app, "Oops")
    logged_in.post(f"{PREFIX}/discard-draft")
    with app.app_context():
        assert Work.query.order_by(Work.sort_order).first().title == "Monsoon Letters"


def test_layout_order_and_hidden(logged_in):
    resp = logged_in.post(f"{PREFIX}/layout", data={"order": ["clients", "book", "about", "process", "work"],
                                                    "hidden": ["process"]})
    assert resp.status_code == 302
    html = logged_in.get("/").get_data(as_text=True)
    assert 'id="process"' not in html
    assert html.index('id="clients"') < html.index('id="book"') < html.index('id="about"') < html.index('id="work"')
    nav = html[html.index('<div class="links">'):html.index('Book Now')]
    assert nav.index("#clients") < nav.index("#about") and "#process" not in nav


def test_backup_roundtrip(app, logged_in):
    logged_in.post("/book", json={"name": "Asha", "email": "a@example.com", "video_type": "Song", "plan": "A song",
                                   "currency": "INR", "budget": "₹10k – 25k"})
    resp = logged_in.get(f"{PREFIX}/backup/download")
    assert resp.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(resp.data))
    assert {"content.json", "requests.json", "files.json", "backup.json"} <= set(z.namelist())
    assert "password" not in z.read("content.json").decode().lower()
    # Wreck the draft and lose the request, then restore.
    _rename_first_work(app, "Broken")
    with app.app_context():
        BookingRequest.query.delete()
        db.session.commit()
    resp = logged_in.post(f"{PREFIX}/backup/restore", data={"backup": (io.BytesIO(resp.data), "b.zip"),
                                                            "parts": ["content", "requests", "files"]},
                          content_type="multipart/form-data")
    assert resp.status_code == 302
    with app.app_context():
        assert Work.query.order_by(Work.sort_order).first().title == "Monsoon Letters"
        assert BookingRequest.query.count() == 1


def test_restore_rejects_junk(logged_in):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("content.json", json.dumps({"format": 99}))
    buf.seek(0)
    resp = logged_in.post(f"{PREFIX}/backup/restore", data={"backup": (buf, "x.zip")}, content_type="multipart/form-data",
                          follow_redirects=True)
    assert "Could not read the backup" in resp.get_data(as_text=True)
