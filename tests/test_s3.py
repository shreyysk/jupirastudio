"""STORAGE_BACKEND=s3 against a fake bucket (moto), so it works the same for Cloudflare R2 or AWS S3."""
import io
import json

import boto3
import pytest
from moto import mock_aws
from PIL import Image

from .conftest import PREFIX, login, make_app

from jupira.extensions import db
from jupira.models import AdminUser, BookingRequest, MediaFile
from jupira.security import hash_password, new_totp_secret


def _jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (1200, 800), (180, 140, 90)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def s3app(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="jupira-media")
        s3.create_bucket(Bucket="jupira-private")
        app = make_app(STORAGE_BACKEND="s3", S3_BUCKET="jupira-media", S3_REGION="us-east-1",
                       S3_PUBLIC_URL="https://media.jupira.example", S3_PRIVATE_BUCKET="jupira-private",
                       PUBLIC_API_URL="https://api.jupira.example")
        with app.app_context():
            secret = new_totp_secret()
            db.session.add(AdminUser(username="boss", password_hash=hash_password("a-very-long-test-password"),
                                     totp_secret=secret))
            db.session.commit()
        yield app, s3, {"username": "boss", "secret": secret}


def test_uploads_go_to_the_bucket(s3app):
    app, s3, admin = s3app
    c = app.test_client()
    assert login(c, admin).status_code == 302
    resp = c.post(f"{PREFIX}/files/", data={"files": (io.BytesIO(_jpeg()), "poster.jpg"), "title": ""},
                  content_type="multipart/form-data")
    assert resp.status_code in (200, 302)
    with app.app_context():
        mf = MediaFile.query.one()
        assert mf.backend == "s3"
        from jupira.storage import get_storage, image_url, media_url
        assert media_url(None, mf.key) == f"https://media.jupira.example/{mf.key}"
        assert image_url(None, mf.key, 480) == f"https://media.jupira.example/{mf.key}.w480.webp"
        key = mf.key
    names = {o["Key"] for o in s3.list_objects_v2(Bucket="jupira-media")["Contents"]}
    assert key in names and f"{key}.w480.webp" in names
    head = s3.head_object(Bucket="jupira-media", Key=key)
    assert head["ContentType"] == "image/jpeg" and "immutable" in head["CacheControl"]
    # /media hands out a signed link too (for a bucket without a public address).
    r = c.get(f"/media/{key}")
    assert r.status_code == 302 and "X-Amz-Signature" in r.headers["Location"]


def test_booking_files_go_to_the_private_bucket(s3app):
    app, s3, admin = s3app
    c = app.test_client()
    payload = {"name": "Asha", "email": "asha@example.com", "video_type": "Song", "plan": "x", "currency": "INR",
               "budget": "₹25k – 50k"}
    resp = c.post("/book", data={"payload": json.dumps(payload), "files": [(io.BytesIO(b"%PDF hi"), "brief.pdf")]},
                  content_type="multipart/form-data")
    assert resp.status_code == 200, resp.get_json()
    with app.app_context():
        req = BookingRequest.query.one()
        rid, aid, key = req.id, req.attachments[0].id, req.attachments[0].key
    assert s3.get_object(Bucket="jupira-private", Key=key)["Body"].read() == b"%PDF hi"
    assert "Contents" not in s3.list_objects_v2(Bucket="jupira-media")
    login(c, admin)
    r = c.get(f"{PREFIX}/requests/{rid}/files/{aid}")
    assert r.status_code == 302 and "jupira-private" in r.headers["Location"]
    assert "attachment" in r.headers["Location"]
    c.post(f"{PREFIX}/requests/{rid}/delete")
    assert "Contents" not in s3.list_objects_v2(Bucket="jupira-private")


def test_backup_and_export_with_bucket(s3app, tmp_path):
    app, s3, admin = s3app
    c = app.test_client()
    login(c, admin)
    c.post(f"{PREFIX}/files/", data={"files": (io.BytesIO(_jpeg()), "p.jpg"), "title": ""},
           content_type="multipart/form-data")
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(c.get(f"{PREFIX}/backup/download?files=1").data))
    assert any(n.startswith("uploads/image/") for n in z.namelist())
    with app.app_context():
        from jupira.site import publish
        from jupira.static_export import export_to_folder
        publish("go")
        summary = export_to_folder(str(tmp_path / "site"))
    assert summary["media"] == 0  # the pages point at the bucket's public address instead
