import io

from jupira.extensions import db
from jupira.models import Client, MediaFile, Work
from jupira.storage import R2Storage

from .conftest import PREFIX

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


def _upload(client, name, data):
    return client.post(f"{PREFIX}/files/", data={"files": (io.BytesIO(data), name), "title": ""},
                       content_type="multipart/form-data")


def test_upload_and_serve(app, logged_in):
    assert _upload(logged_in, "clip.mp4", MP4).status_code == 302
    with app.app_context():
        mf = MediaFile.query.one()
        assert mf.kind == "video" and mf.content_type == "video/mp4" and mf.size_bytes == len(MP4)
        key = mf.key
    resp = logged_in.get(f"/media/{key}", headers={"Range": "bytes=0-9"})
    assert resp.status_code == 206
    assert resp.headers["Content-Type"] == "video/mp4"
    assert logged_in.get("/media/video/../../etc/passwd").status_code == 404
    assert logged_in.get("/media/video/2026/01/unknown.mp4").status_code == 404


def test_bad_file_types_are_refused(app, logged_in):
    resp = _upload(logged_in, "evil.svg", b"<svg onload=alert(1)>")
    assert resp.status_code == 302
    with app.app_context():
        assert MediaFile.query.count() == 0


def test_work_upload_and_pick(app, logged_in):
    resp = logged_in.post(f"{PREFIX}/works/1/edit", data={
        "title": "Monsoon Letters", "category": "Micro Dramas", "sort_order": "0", "is_published": "y",
        "video_file": (io.BytesIO(MP4), "full.mp4"), "poster_file": (io.BytesIO(PNG), "poster.png")},
        content_type="multipart/form-data")
    assert resp.status_code == 302
    with app.app_context():
        w = db.session.get(Work, 1)
        assert w.video_key.startswith("video/") and w.poster_key.startswith("image/")
        poster_id = MediaFile.query.filter_by(kind="image").one().id
    html = logged_in.get("/").get_data(as_text=True)
    assert "/media/video/" in html  # full video in the page data
    # Wrong kind in a slot is refused.
    resp = logged_in.post(f"{PREFIX}/works/2/edit", data={
        "title": "Neon Raga", "category": "Songs", "sort_order": "1", "is_published": "y",
        "video_file": (io.BytesIO(PNG), "nope.png")}, content_type="multipart/form-data")
    assert resp.status_code == 200
    # Picking an existing file from Files.
    resp = logged_in.post(f"{PREFIX}/clients/1/edit", data={"name": "Surili Didi", "sort_order": "0", "is_visible": "y",
                                                         "logo_pick": str(poster_id)})
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.get(Client, 1).logo_key.startswith("image/")


def test_delete_file_in_use_needs_force(app, logged_in):
    test_work_upload_and_pick(app, logged_in)
    with app.app_context():
        mf = MediaFile.query.filter_by(kind="video").one()
        fid, key = mf.id, mf.key
    logged_in.post(f"{PREFIX}/files/{fid}/delete")
    with app.app_context():
        assert db.session.get(MediaFile, fid) is not None
    logged_in.post(f"{PREFIX}/files/{fid}/delete", data={"force": "1"})
    with app.app_context():
        assert db.session.get(MediaFile, fid) is None
        assert db.session.get(Work, 1).video_key is None
    assert logged_in.get(f"/media/{key}").status_code == 404


def test_reorder_and_toggle(app, logged_in):
    with app.app_context():
        ids = [w.id for w in Work.query.order_by(Work.sort_order).all()]
    new = [ids[2], ids[0], ids[1]] + ids[3:]
    assert logged_in.post(f"{PREFIX}/works/reorder", json={"ids": new}).status_code == 200
    with app.app_context():
        assert [w.id for w in Work.query.order_by(Work.sort_order).all()] == new
    # A filtered subset keeps everyone else in place.
    with app.app_context():
        songs = [w.id for w in Work.query.filter_by(category="Songs").order_by(Work.sort_order).all()]
    logged_in.post(f"{PREFIX}/works/reorder", json={"ids": list(reversed(songs))})
    with app.app_context():
        order = [w.id for w in Work.query.order_by(Work.sort_order).all()]
        assert [i for i in order if i not in songs] == [i for i in new if i not in songs]
        assert [i for i in order if i in songs] == list(reversed(songs))
    assert logged_in.post(f"{PREFIX}/works/reorder", json={"ids": [999]}).status_code == 400
    # Hide one work.
    logged_in.post(f"{PREFIX}/works/{ids[0]}/toggle")
    with app.app_context():
        title = db.session.get(Work, ids[0]).title
        assert db.session.get(Work, ids[0]).is_published is False
    assert title not in logged_in.get("/").get_data(as_text=True)


def test_public_requests_are_small(client):
    resp = client.post("/book", data=b"x" * (128 * 1024), content_type="application/json")
    assert resp.status_code == 413


class FakeS3:
    def __init__(self):
        self.objects = {}

    def upload_fileobj(self, fileobj, bucket, key, ExtraArgs=None):
        self.objects[key] = (fileobj.read(), ExtraArgs)

    def head_object(self, Bucket, Key):
        return {"ContentLength": len(self.objects[Key][0])}

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://signed.example/{Params['Key']}"


def test_r2_backend():
    fake = FakeS3()
    store = R2Storage({"R2_BUCKET": "b", "R2_PUBLIC_URL": "https://media.example.com/"}, client=fake)
    assert store.save(io.BytesIO(PNG), "image/2026/01/a.png", "image/png") == len(PNG)
    assert fake.objects["image/2026/01/a.png"][1]["ContentType"] == "image/png"
    assert store.url("image/2026/01/a.png") == "https://media.example.com/image/2026/01/a.png"
    store.save(io.BytesIO(b"%PDF"), "document/2026/01/a.pdf", "application/pdf")
    assert fake.objects["document/2026/01/a.pdf"][1]["ContentDisposition"] == "attachment"
    store.delete("image/2026/01/a.png")
    assert "image/2026/01/a.png" not in fake.objects
    private = R2Storage({"R2_BUCKET": "b"}, client=fake)
    assert private.url("x.png").startswith("https://signed.example/")
