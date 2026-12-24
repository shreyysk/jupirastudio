"""The upload workflow: checks, direct-to-bucket uploads, the free-storage stop, the guide and the site feed."""
import importlib.util
import io
import json
import os
import zipfile
from urllib.parse import urlsplit

import pytest

from jupira.extensions import db
from jupira.media import start_direct
from jupira.models import MediaFile, Work
from jupira.site import publish
from jupira.storage import S3Storage, get_storage

from .conftest import PREFIX, login, make_app
from .test_media import MP4, PNG, _upload
from .test_s3 import s3app  # noqa: F401 - fixture

UP = f"{PREFIX}/files/upload"


def test_upload_steps_need_sign_in(client):
    for step in ("start", "finish", "send", "ping"):
        assert client.post(f"{UP}/{step}", json={}).status_code == 404
    assert client.get(f"{PREFIX}/files/guide").status_code == 404


def test_local_upload_goes_through_the_app(app, logged_in):
    r = logged_in.post(f"{UP}/start", json={"name": "a.mp4", "size": 10}).get_json()
    assert r == {"ok": True, "direct": None}
    r = logged_in.post(f"{UP}/send", data={"file": (io.BytesIO(MP4), "a.mp4"), "title": "Clip"},
                       content_type="multipart/form-data").get_json()
    assert r["ok"] and r["label"] == "Clip" and r["kind"] == "video"


@pytest.mark.parametrize("body, words", [
    ({"name": "a.mkv", "size": 5}, "not an allowed file type"),
    ({"name": "a.png", "size": 5, "kind": "video"}, "a video is needed"),
    ({"name": "a.png", "size": 0}, "empty"),
    ({"name": "a.png", "size": 21 * 1024 * 1024}, "The most for an image is 20 MB"),
])
def test_friendly_refusals_before_sending(logged_in, body, words):
    r = logged_in.post(f"{UP}/start", json=body)
    assert r.status_code == 400 and words in r.get_json()["error"]


def test_renamed_file_is_refused(app, logged_in):
    _upload(logged_in, "photo.jpg", PNG)
    with app.app_context():
        assert MediaFile.query.count() == 0


def _direct(app, s3, name="film.mp4", data=MP4, claim=None):
    with app.app_context():
        d = start_direct(name, claim or len(data))
        key = d["url"].split("?")[0].split("/video/")[1]
    s3.put_object(Bucket="jupira-media", Key=f"video/{key}", Body=data, ContentType="video/mp4")
    return d, f"video/{key}"


def test_direct_upload(s3app):  # noqa: F811
    app, s3, admin = s3app
    c = app.test_client()
    login(c, admin)
    d, key = _direct(app, s3)
    assert d["headers"]["Content-Type"] == "video/mp4"
    first = c.post(f"{UP}/finish", json={"ticket": d["ticket"], "title": "Film"}).get_json()
    assert first["ok"] and c.post(f"{UP}/finish", json={"ticket": d["ticket"]}).get_json()["id"] == first["id"]
    with app.app_context():
        mf = MediaFile.query.one()
        assert (mf.key, mf.size_bytes, mf.title) == (key, len(MP4), "Film")
    # Images keep going through the app, which makes their small copies.
    assert c.post(f"{UP}/start", json={"name": "a.png", "size": 9}).get_json()["direct"] is None
    # The page may talk to the bucket; other admin pages and the public site may not.
    parts = urlsplit(d["url"])
    origin = f"{parts.scheme}://{parts.netloc}"
    assert origin in c.get(f"{PREFIX}/files/").headers["Content-Security-Policy"]
    assert origin not in c.get(f"{PREFIX}/account").headers["Content-Security-Policy"]
    assert "blob:" not in c.get("/").headers["Content-Security-Policy"]


@pytest.mark.parametrize("data, claim", [(b"not a video at all", None), (MP4, 999)])
def test_bad_direct_uploads_leave_nothing(s3app, data, claim):  # noqa: F811
    app, s3, admin = s3app
    c = app.test_client()
    login(c, admin)
    d, _key = _direct(app, s3, data=data, claim=claim)
    assert c.post(f"{UP}/finish", json={"ticket": d["ticket"]}).status_code == 400
    assert c.post(f"{UP}/finish", json={"ticket": "made-up"}).status_code == 400
    assert "Contents" not in s3.list_objects_v2(Bucket="jupira-media")
    with app.app_context():
        assert MediaFile.query.count() == 0


def test_r2_links_point_at_the_account_address():
    s = S3Storage("jupira-media", endpoint_url="https://abc.r2.cloudflarestorage.com", region="auto", access_key="k", secret_key="s")
    url, _ = s.direct_upload("video/a.mp4", "video/mp4")
    assert url.startswith(s.upload_origin() + "/") and "checksum" not in url.lower()
    assert "cache-control" in url and "content-type" in url  # signed, so the browser can't send something else


def test_uploads_stop_before_the_free_storage_is_full(s3app):  # noqa: F811
    app, s3, admin = s3app
    app.config["STORAGE_LIMIT_GB"] = 1e-6  # 1000 bytes, so uploads stop at 950
    s3.put_object(Bucket="jupira-private", Key="booking/x.pdf", Body=b"x" * 800)
    c = app.test_client()
    login(c, admin)
    r = c.post(f"{UP}/start", json={"name": "a.mp4", "size": 151})
    assert r.status_code == 400 and "free storage is left" in r.get_json()["error"]
    assert c.post(f"{UP}/start", json={"name": "a.mp4", "size": 150}).status_code == 200
    assert "Getting full" in c.get(f"{PREFIX}/files/").get_data(as_text=True)
    payload = {"name": "Asha", "email": "asha@example.com", "video_type": "Song", "plan": "x", "currency": "INR",
               "budget": "₹25k – 50k"}
    r = c.post("/book", data={"payload": json.dumps(payload), "files": [(io.BytesIO(b"%PDF" + b"y" * 300), "b.pdf")]},
               content_type="multipart/form-data")
    assert r.status_code == 400 and "paste a link" in r.get_json()["error"]


def test_meter_survives_a_silent_bucket(s3app, monkeypatch):  # noqa: F811
    app, _s3, admin = s3app
    c = app.test_client()
    login(c, admin)

    def down(self):
        raise RuntimeError("bucket is away")
    monkeypatch.setattr(S3Storage, "used_bytes", down)
    assert "(estimate)" in c.get(f"{PREFIX}/files/").get_data(as_text=True)


def _work_with_video(app, logged_in):
    logged_in.post(f"{PREFIX}/works/1/edit", data={
        "title": "Monsoon Letters", "category": "Micro Dramas", "sort_order": "0", "is_published": "y",
        "video_file": (io.BytesIO(MP4), "full.mp4")}, content_type="multipart/form-data")
    with app.app_context():
        return MediaFile.query.one().id


def test_files_on_the_live_site_are_kept(app, logged_in):
    fid = _work_with_video(app, logged_in)
    with app.app_context():
        publish("live")
        old = db.session.get(MediaFile, fid).key
    new = logged_in.post(f"{UP}/send", data={"file": (io.BytesIO(MP4), "v2.mp4")}, content_type="multipart/form-data").get_json()["id"]
    logged_in.post(f"{PREFIX}/files/{fid}/replace", data={"uploaded_id": str(new)})
    unused = f"{PREFIX}/files/?kind=unused"
    with app.app_context():
        assert db.session.get(Work, 1).video_key == db.session.get(MediaFile, new).key
        assert get_storage().exists(old)  # visitors still watch the old one
    assert "Old version" not in logged_in.get(unused).get_data(as_text=True)
    logged_in.post(f"{PREFIX}/files/{fid}/delete")
    with app.app_context():
        assert db.session.get(MediaFile, fid) is not None
        publish("now the new one")
    assert "Old version" in logged_in.get(unused).get_data(as_text=True)
    logged_in.post(f"{PREFIX}/files/{fid}/delete")
    with app.app_context():
        assert db.session.get(MediaFile, fid) is None


def test_guide_and_presets(logged_in):
    html = logged_in.get(f"{PREFIX}/files/guide").get_data(as_text=True)
    assert "HandBrake" in html and "MP4" in html
    presets = json.loads(logged_in.get(f"{PREFIX}/files/guide/handbrake-presets").data)["PresetList"]
    assert [p["PresetName"] for p in presets] == ["Jupira full video", "Jupira preview loop"]


# ---------- the published site for the free host ----------

def _pull_site():
    path = os.path.join(os.path.dirname(__file__), "..", "scripts", "pull_site.py")
    spec = importlib.util.spec_from_file_location("pull_site", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_site_feed_only_has_what_is_published(app, client):
    assert client.get("/site-feed/version").status_code == 503
    assert client.get("/site-feed/site.zip").status_code == 503
    with app.app_context():
        publish("one")
        first = client.get("/site-feed/version").get_json()["version"]
        db.session.get(Work, 1).title = "Secret draft title"
        db.session.commit()
    assert client.get("/site-feed/version").get_json()["version"] == first
    z = zipfile.ZipFile(io.BytesIO(client.get("/site-feed/site.zip").data))
    assert "Secret draft title" not in z.read("index.html").decode()
    assert not any(PREFIX.strip("/") in z.read(n).decode("utf-8", "ignore") for n in z.namelist())
    with app.app_context():
        publish("two")
    assert client.get("/site-feed/version").get_json()["version"] != first


def test_site_feed_is_off_without_the_live_database():
    app = make_app(ENV_NAME="production")
    with app.app_context():
        publish("starter content in a temporary database")
    assert app.test_client().get("/site-feed/version").status_code == 503


def test_pull_site_replaces_the_folder_only_when_needed(app, client, tmp_path, monkeypatch, capsys):
    pull = _pull_site()
    calls = []

    def get(url):
        calls.append(url)
        r = client.get(url.removeprefix("https://api.test"))
        return r.data, r.headers
    monkeypatch.setattr(pull, "get", get)
    site = tmp_path / "site"
    site.mkdir()
    (site / "gone.html").write_text("old page")
    with app.app_context():
        publish("one")
    pull.main("https://api.test/", str(site))
    assert (site / "index.html").exists() and not (site / "gone.html").exists()
    pull.main("https://api.test/", str(site))
    assert sum(u.endswith(".zip") for u in calls) == 1

    broken = io.BytesIO()
    with zipfile.ZipFile(broken, "w") as z:
        z.writestr("index.html", "half")
    monkeypatch.setattr(pull, "get", lambda url: (b'{"version": "x"}', {}) if url.endswith("version") else (broken.getvalue(), {}))
    with pytest.raises(SystemExit):
        pull.main("https://api.test/", str(site))
    assert (site / "static").is_dir()  # the good copy is untouched
    monkeypatch.setattr(pull, "get", lambda url: (None, None))
    pull.main("https://api.test/", str(site))
    assert "Deploy the newest version" in capsys.readouterr().out


# ---------- cover pictures ----------

def test_cover_shows_in_the_grid_when_there_is_no_loop(app, logged_in):
    pic = logged_in.post(f"{UP}/send", data={"file": (io.BytesIO(PNG), "c.png")}, content_type="multipart/form-data").get_json()["id"]
    assert 'class="cover"' not in logged_in.get("/").get_data(as_text=True)
    logged_in.post(f"{PREFIX}/works/1/edit", data={"title": "Monsoon Letters", "category": "Micro Dramas", "sort_order": "0",
                                                   "is_published": "y", "poster_pick": str(pic)})
    html = logged_in.get("/").get_data(as_text=True)
    assert html.count('class="cover"') == 1 and "/media/image/" in html


def test_cover_picker_gets_the_video_in_small_pieces(s3app):  # noqa: F811
    app, s3, admin = s3app
    c = app.test_client()
    data = MP4 + b"v" * (5 * 1024 * 1024)
    d, _key = _direct(app, s3, data=data)
    url = f"{PREFIX}/files/1/play"
    assert c.get(url).status_code == 404  # signed-in admins only
    login(c, admin)
    c.post(f"{UP}/finish", json={"ticket": d["ticket"]})
    r = c.get(url, headers={"Range": "bytes=0-"})
    assert r.status_code == 206 and r.data == data[:S3Storage.PLAY_CHUNK]
    assert r.headers["Content-Range"] == f"bytes 0-{S3Storage.PLAY_CHUNK - 1}/{len(data)}"
    assert c.get(url, headers={"Range": f"bytes={len(data) - 3}-"}).data == data[-3:]
    assert c.get(url, headers={"Range": "bytes=2-5"}).data == data[2:6]
    assert c.get(url, headers={"Range": f"bytes={len(data)}-"}).status_code == 416
    r = c.get(url + "?direct=1")
    assert r.status_code == 302 and "X-Amz-Signature" in r.headers["Location"]


def test_cover_picker_plays_local_files_and_only_videos(app, logged_in):
    for name, data in (("a.mp4", MP4), ("b.png", PNG)):
        logged_in.post(f"{UP}/send", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")
    assert logged_in.get(f"{PREFIX}/files/1/play", headers={"Range": "bytes=0-9"}).data == MP4[:10]
    assert logged_in.get(f"{PREFIX}/files/2/play").status_code == 404
    assert "Pick a frame from the video" in logged_in.get(f"{PREFIX}/works/1/edit").get_data(as_text=True)
    assert "Pick a frame" not in logged_in.get(f"{PREFIX}/reviews/1/edit").get_data(as_text=True)
