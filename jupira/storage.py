"""Where uploaded files live.

Today there is one backend: files go to UPLOAD_FOLDER (instance/uploads by
default) and the app serves them at /media/... . Every backend has the same
three methods (save, delete, url), so a cloud bucket can be added later in
get_storage() without touching the rest of the app.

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


def get_storage():
    app = current_app
    store = app.extensions.get("jupira_storage")
    if store is None:
        store = LocalStorage(app.config["UPLOAD_FOLDER"])
        app.extensions["jupira_storage"] = store
    return store


def media_url(url=None, key=None):
    if key:
        return get_storage().url(key)
    return url or None
