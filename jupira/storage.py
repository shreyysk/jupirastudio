"""Where media files live.

Round one: admins paste direct links to .mp4 and image files, so the
"url" backend just returns what was stored. A later round adds an "r2" backend
(Cloudflare R2, S3-compatible) that uploads files, stores the object key in the
model's *_key column and builds the public URL from it. Templates always call
`media_url()`, so nothing else has to change when R2 arrives.
"""
from flask import current_app


def media_url(url=None, key=None):
    backend = current_app.config.get("STORAGE_BACKEND", "url")
    if backend == "url" or not key:
        return url or None
    raise NotImplementedError(f"Storage backend {backend!r} is not built yet")
