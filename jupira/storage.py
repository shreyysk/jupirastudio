"""Where uploaded files live.

Two backends, picked with STORAGE_BACKEND:
  local - files go to instance/uploads and are served by the app at /media/...
          (good for running on your computer)
  r2    - files go to a Cloudflare R2 bucket (S3-compatible) and are served
          from R2_PUBLIC_URL (an r2.dev address or your own domain)

Models keep a *_key column (the file's key in storage) next to a *_url column
(a pasted link). Templates call media_url(url, key): an uploaded file wins,
otherwise the pasted link is used.
"""
import os
import uuid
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

    def delete(self, key):
        try:
            os.remove(self.path(key))
        except FileNotFoundError:
            pass

    def url(self, key):
        return url_for("public.media", key=key)


class R2Storage:
    name = "r2"

    def __init__(self, cfg, client=None):
        self.bucket = cfg["R2_BUCKET"]
        self.public_url = (cfg.get("R2_PUBLIC_URL") or "").rstrip("/")
        if client is None:
            import boto3
            from botocore.config import Config as BotoConfig

            client = boto3.client(
                "s3",
                endpoint_url=f"https://{cfg['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                aws_access_key_id=cfg["R2_ACCESS_KEY_ID"],
                aws_secret_access_key=cfg["R2_SECRET_ACCESS_KEY"],
                region_name="auto",
                config=BotoConfig(signature_version="s3v4", retries={"max_attempts": 3}),
            )
        self.client = client

    def save(self, fileobj, key, content_type):
        kind = EXT_INFO.get(os.path.splitext(key)[1].lower(), ("document", ""))[0]
        extra = {"ContentType": content_type, "CacheControl": "public, max-age=31536000, immutable"}
        if kind not in INLINE_KINDS:
            extra["ContentDisposition"] = "attachment"
        self.client.upload_fileobj(fileobj, self.bucket, key, ExtraArgs=extra)
        try:
            return self.client.head_object(Bucket=self.bucket, Key=key).get("ContentLength")
        except Exception:  # size is only informational
            return None

    def delete(self, key):
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def url(self, key):
        if self.public_url:
            return f"{self.public_url}/{key}"
        # No public address set: hand out a link that works for an hour.
        return self.client.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=3600)


R2_SETTINGS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")


def get_storage():
    app = current_app
    store = app.extensions.get("jupira_storage")
    if store is None:
        if app.config.get("STORAGE_BACKEND", "local") == "r2":
            missing = [k for k in R2_SETTINGS if not app.config.get(k)]
            if missing:
                raise RuntimeError("STORAGE_BACKEND=r2 needs " + ", ".join(missing))
            store = R2Storage(app.config)
        else:
            store = LocalStorage(app.config["UPLOAD_FOLDER"])
        app.extensions["jupira_storage"] = store
    return store


def media_url(url=None, key=None):
    if key:
        return get_storage().url(key)
    return url or None
