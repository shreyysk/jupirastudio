"""Where uploaded files live.

Today there is one backend: files go to UPLOAD_FOLDER (instance/uploads by
default) and the app serves them at /media/... . Every backend has the same
three methods (save, delete, url), so a cloud bucket can be added later in
get_storage() without touching the rest of the app.

Models keep a *_key column (the file's key in storage) next to a *_url column
(a pasted link). Templates call media_url(url, key): an uploaded file wins,
otherwise the pasted link is used.
"""
import io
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
        with Image.open(store.path(key)) as im:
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
    store = get_storage()
    try:
        return os.path.isfile(store.path(variant_key(key, width)))
    except (AttributeError, UploadError):
        return False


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
