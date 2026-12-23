"""Where uploaded files live.

Two backends, picked with STORAGE_BACKEND:

- "local" (default): files go to UPLOAD_FOLDER (instance/uploads) and the app
  serves them at /media/... .
- "s3": any S3-compatible bucket (Cloudflare R2, AWS S3, Backblaze B2, Wasabi,
  MinIO...). Set the S3_* variables in .env. With S3_PUBLIC_URL set, visitors
  load files straight from the bucket's public address; without it, /media/...
  hands out short-lived signed links.

Both have the same methods (save, delete, url, exists, open, send), so the
rest of the app does not care which one is used.

Models keep a *_key column (the file's key in storage) next to a *_url column
(a pasted link). Templates call media_url(url, key): an uploaded file wins,
otherwise the pasted link is used.
"""
import contextlib
import io
import os
import re
import time
import uuid
from urllib.parse import quote, urlsplit
from datetime import datetime, timezone

from flask import current_app, url_for

# What admins may upload. The content type we serve comes from this table,
# never from what the browser claims. SVG is left out on purpose (it can carry scripts).
ALLOWED = {
    "video": {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".m4v": "video/mp4"},
    "image": {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
              ".gif": "image/gif", ".avif": "image/avif"},
    "document": {".pdf": "application/pdf", ".txt": "text/plain", ".zip": "application/zip",
                 ".doc": "application/msword",
                 ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
}
EXT_INFO = {ext: (kind, ctype) for kind, table in ALLOWED.items() for ext, ctype in table.items()}
INLINE_KINDS = {"video", "image"}


class UploadError(ValueError):
    pass


def classify(filename):
    """Return (kind, extension, content_type) for an allowed file name, else raise UploadError."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in EXT_INFO:
        allowed = ", ".join(sorted(EXT_INFO))
        raise UploadError(f"“{filename}” is not an allowed file type. Allowed: {allowed}")
    kind, ctype = EXT_INFO[ext]
    return kind, ext, ctype


def new_key(kind, ext):
    now = datetime.now(timezone.utc)
    return f"{kind}/{now:%Y/%m}/{uuid.uuid4().hex}{ext}"


class LocalStorage:
    name = "local"

    def __init__(self, root):
        self.root = root

    def path(self, key):
        root = os.path.realpath(self.root)
        path = os.path.realpath(os.path.join(root, key))
        if not path.startswith(root + os.sep):
            raise UploadError("Bad file key")
        return path

    def save(self, fileobj, key, content_type):
        path = self.path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as out:
            while chunk := fileobj.read(1024 * 1024):
                out.write(chunk)
        return os.path.getsize(path)

    def used_bytes(self):
        return sum(os.path.getsize(os.path.join(folder, name))
                   for folder, _dirs, names in os.walk(self.root) for name in names)

    def upload_origin(self):
        return None  # the browser always sends files through this app

    def delete(self, key):
        try:
            os.remove(self.path(key))
        except FileNotFoundError:
            pass

    def url(self, key):
        return url_for("public.media", key=key)

    def play(self, key, mimetype, direct=False):
        return self.send(key, mimetype)

    def exists(self, key):
        try:
            return os.path.isfile(self.path(key))
        except UploadError:
            return False

    def open(self, key):
        return open(self.path(key), "rb")

    def send(self, key, mimetype, download_name=None, as_attachment=False, max_age=60 * 60 * 24 * 365):
        from flask import abort, send_file
        if not self.exists(key):
            abort(404)
        return send_file(self.path(key), mimetype=mimetype, conditional=True, max_age=max_age,
                         as_attachment=as_attachment, download_name=download_name)


class S3Storage:
    """Any S3-compatible bucket (Cloudflare R2, AWS S3, B2, Wasabi, MinIO)."""

    name = "s3"
    SIGNED_SECONDS = 60 * 60

    def __init__(self, bucket, endpoint_url=None, region=None, access_key=None, secret_key=None, public_url=None,
                 private_bucket=None, client=None):
        if not bucket:
            raise RuntimeError("STORAGE_BACKEND=s3 needs S3_BUCKET (and the other S3_* settings).")
        self.bucket = bucket
        self.private_bucket = private_bucket or bucket
        self.public_url = (public_url or "").rstrip("/")
        if client is None:
            import boto3
            from botocore.config import Config as BotoConfig
            client = boto3.client("s3", endpoint_url=endpoint_url or None, region_name=region or None,
                                  aws_access_key_id=access_key or None, aws_secret_access_key=secret_key or None,
                                  config=BotoConfig(signature_version="s3v4", retries={"max_attempts": 4}))
        self.client = client
        self._used = None  # (bytes, checked_at)
        self._origin = None
        self._seen = {}  # key -> (exists, checked_at); avoids asking the bucket on every page view

    def _bucket_for(self, key):
        # Files visitors send with the booking form can live in a separate, private bucket.
        return self.private_bucket if key.startswith("booking/") else self.bucket

    @staticmethod
    def _check(key):
        if not key or key.startswith("/") or ".." in key.split("/"):
            raise UploadError("Bad file key")
        return key

    PUBLIC_CACHE = "public, max-age=31536000, immutable"

    def save(self, fileobj, key, content_type):
        self._check(key)
        self._used = None
        cache = "private, no-store" if key.startswith("booking/") else self.PUBLIC_CACHE
        self.client.upload_fileobj(fileobj, self._bucket_for(key), key,
                                   ExtraArgs={"ContentType": content_type, "CacheControl": cache})
        self._seen[key] = (True, time.time())
        head = self.client.head_object(Bucket=self._bucket_for(key), Key=key)
        return head.get("ContentLength")

    # ---------- uploads that go straight from the browser to the bucket ----------

    def direct_upload(self, key, content_type):
        """A one-hour link the browser can PUT one file to, and the headers it must send with it."""
        self._check(key)
        url = self.client.generate_presigned_url(
            "put_object", Params={"Bucket": self._bucket_for(key), "Key": key, "ContentType": content_type,
                                  "CacheControl": self.PUBLIC_CACHE}, ExpiresIn=60 * 60)
        return url, {"Content-Type": content_type, "Cache-Control": self.PUBLIC_CACHE}

    def upload_origin(self):
        """Where those links point, for the admin's Content-Security-Policy."""
        if self._origin is None:
            p = urlsplit(self.direct_upload("video/x", "video/mp4")[0])
            self._origin = f"{p.scheme}://{p.netloc}"
        return self._origin

    def uploaded(self, key):
        """(size, first bytes) of a file the browser just sent, or None if it is not there."""
        from botocore.exceptions import ClientError
        self._check(key)
        self._used = None
        try:
            size = self.client.head_object(Bucket=self._bucket_for(key), Key=key)["ContentLength"]
            start = b""
            if size:
                start = self.client.get_object(Bucket=self._bucket_for(key), Key=key, Range="bytes=0-1023")["Body"].read()
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        self._seen[key] = (True, time.time())
        return size, start

    PLAY_CHUNK = 1024 * 1024

    def play(self, key, mimetype, direct=False):
        """A video for the cover picker, which copies a frame out of it.

        direct: a signed link to the bucket. Browsers allow the copy only when the bucket's CORS policy has GET.
        Otherwise the video comes through this app, a small piece at a time to keep the server's traffic low.
        """
        from botocore.exceptions import ClientError
        from flask import Response, abort, redirect, request
        if direct:
            return redirect(self.client.generate_presigned_url(
                "get_object", Params={"Bucket": self._bucket_for(self._check(key)), "Key": key,
                                      "ResponseContentType": mimetype}, ExpiresIn=self.SIGNED_SECONDS))
        self._check(key)
        m = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("Range", ""))
        start = int(m.group(1)) if m else 0
        end = start + self.PLAY_CHUNK - 1
        if m and m.group(2):
            end = min(end, int(m.group(2)))
        try:
            obj = self.client.get_object(Bucket=self._bucket_for(key), Key=key, Range=f"bytes={start}-{end}")
        except ClientError as e:
            abort(416 if e.response.get("Error", {}).get("Code") == "InvalidRange" else 404)
        return Response(obj["Body"].read(), 206, {"Content-Range": obj["ContentRange"], "Accept-Ranges": "bytes"},
                        mimetype=mimetype)

    def used_bytes(self):
        """Everything in the bucket(s), counted by the bucket itself. Remembered for a few minutes."""
        if self._used and time.time() - self._used[1] < 300:
            return self._used[0]
        total = 0
        for bucket in {self.bucket, self.private_bucket}:
            for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=bucket):
                total += sum(o["Size"] for o in page.get("Contents", []))
        self._used = (total, time.time())
        return total

    def delete(self, key):
        self._check(key)
        self._used = None
        self.client.delete_object(Bucket=self._bucket_for(key), Key=key)
        self._seen[key] = (False, time.time())

    def url(self, key):
        if self.public_url and not key.startswith("booking/"):
            return f"{self.public_url}/{quote(key)}"
        return url_for("public.media", key=key)

    def exists(self, key):
        hit = self._seen.get(key)
        if hit and (hit[0] or time.time() - hit[1] < 300):
            return hit[0]
        try:
            self.client.head_object(Bucket=self._bucket_for(key), Key=self._check(key))
            found = True
        except Exception:  # noqa: BLE001 - 404 or no access: treat as missing
            found = False
        if len(self._seen) > 20000:
            self._seen.clear()
        self._seen[key] = (found, time.time())
        return found

    def open(self, key):
        obj = self.client.get_object(Bucket=self._bucket_for(key), Key=self._check(key))
        return contextlib.closing(obj["Body"])

    def signed_url(self, key, download_name=None, as_attachment=False, mimetype=None):
        params = {"Bucket": self._bucket_for(key), "Key": self._check(key)}
        if download_name:
            kind = "attachment" if as_attachment else "inline"
            params["ResponseContentDisposition"] = f"{kind}; filename*=UTF-8''{quote(download_name)}"
        if mimetype:
            params["ResponseContentType"] = mimetype
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=self.SIGNED_SECONDS)

    def send(self, key, mimetype, download_name=None, as_attachment=False, max_age=None):
        from flask import redirect
        resp = redirect(self.signed_url(key, download_name, as_attachment, mimetype), code=302)
        resp.headers["Cache-Control"] = "private, max-age=600"
        return resp


def build_storage(app):
    backend = (app.config.get("STORAGE_BACKEND") or "local").lower()
    if backend == "s3":
        c = app.config
        return S3Storage(c.get("S3_BUCKET"), endpoint_url=c.get("S3_ENDPOINT_URL"), region=c.get("S3_REGION"),
                         access_key=c.get("S3_ACCESS_KEY_ID"), secret_key=c.get("S3_SECRET_ACCESS_KEY"),
                         public_url=c.get("S3_PUBLIC_URL"), private_bucket=c.get("S3_PRIVATE_BUCKET"))
    if backend != "local":
        raise RuntimeError(f"Unknown STORAGE_BACKEND {backend!r}: use local or s3.")
    return LocalStorage(app.config["UPLOAD_FOLDER"])


def get_storage():
    app = current_app
    store = app.extensions.get("jupira_storage")
    if store is None:
        store = build_storage(app)
        app.extensions["jupira_storage"] = store
    return store


def media_url(url=None, key=None):
    if key:
        return get_storage().url(key)
    return url or None


# ---------- smaller copies of uploaded images, for fast loading ----------

IMAGE_WIDTHS = (160, 480, 960, 1600)
RESIZABLE = {".jpg", ".jpeg", ".png", ".webp", ".avif"}  # GIFs keep their animation, so they are left alone


def variant_key(key, width):
    return f"{key}.w{width}.webp"


def make_variants(key):
    """Write WebP copies of an uploaded image at a few widths. Returns how many were made."""
    if os.path.splitext(key)[1].lower() not in RESIZABLE:
        return 0
    store = get_storage()
    try:
        from PIL import Image, ImageOps
        with store.open(key) as fh, Image.open(io.BytesIO(fh.read())) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            made = 0
            for w in IMAGE_WIDTHS:
                copy = im.copy()
                if copy.width > w:
                    copy.thumbnail((w, 10000))
                buf = io.BytesIO()
                copy.save(buf, "WEBP", quality=80, method=4)
                buf.seek(0)
                store.save(buf, variant_key(key, w), "image/webp")
                made += 1
            return made
    except Exception:  # a broken or unusual image: the original is still served
        return 0


def delete_variants(key):
    store = get_storage()
    for w in IMAGE_WIDTHS:
        store.delete(variant_key(key, w))


def _has_variant(key, width):
    return get_storage().exists(variant_key(key, width))


def image_url(url=None, key=None, width=960):
    """Best small copy of an uploaded image (or the pasted link as it is)."""
    if key:
        for w in IMAGE_WIDTHS:
            if w >= width and _has_variant(key, w):
                return get_storage().url(variant_key(key, w))
    return media_url(url, key)


def image_srcset(key):
    if not key:
        return ""
    store = get_storage()
    return ", ".join(f"{store.url(variant_key(key, w))} {w}w" for w in IMAGE_WIDTHS if _has_variant(key, w))
