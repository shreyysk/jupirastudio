"""Turn the published site into plain files for a static host such as Vercel or Netlify.

The pages are rendered by the app itself (same templates, same design), from the
published version only. Bookings and stats still go to the Flask server at
PUBLIC_API_URL, so the admin keeps working where it is hosted.

    flask export-static --out site
"""
import functools
import hashlib
import io
import json
import os
import re
import shutil
import zipfile
from urllib.parse import urlsplit

from flask import current_app

from .models import CATEGORIES
from .site import live_snapshot, published_version
from .storage import IMAGE_WIDTHS, get_storage, variant_key
from .text import slugify

# Shows Bing and other IndexNow search engines that a message about new pages comes from this site
# (scripts/tell_search_engines.py). Public by design.
INDEXNOW_KEY = "0dce22e24848167adf1aef355313ea6c"

# The logo in browser tabs and beside our Google results, at addresses that never change: {address: file in static/}.
FAVICONS = {"favicon.ico": "img/favicon.ico", "favicon.png": "img/icon-192.png"}

ENVIRON = {"jupira.static_export": True}


class ExportError(RuntimeError):
    pass


@functools.lru_cache(maxsize=1)
def code_stamp():
    """Changes when the design or the code behind the pages changes, so that reaches the static copy too."""
    here = os.path.dirname(__file__)
    digest = hashlib.sha256()
    for folder in ("static", os.path.join("templates", "public")):
        for root, dirs, files in os.walk(os.path.join(here, folder)):
            dirs.sort()
            for name in sorted(files):
                with open(os.path.join(root, name), "rb") as fh:
                    digest.update(name.encode() + fh.read())
    for folder in ("", "public"):
        for name in sorted(os.listdir(os.path.join(here, folder))):
            if name.endswith(".py"):
                with open(os.path.join(here, folder, name), "rb") as fh:
                    digest.update(name.encode() + fh.read())
    return digest.hexdigest()[:10]


def _pages(snap):
    """(url, file) pairs. Vercel (cleanUrls) and Netlify serve /work/x from work/x.html and /work/ from work/index.html."""
    works = [w for w in snap["works"] if w.get("is_published")]
    pages = [("/", "index.html"), ("/robots.txt", "robots.txt"), ("/sitemap.xml", "sitemap.xml")]
    cases = [w for w in works if w.get("has_case_study") and w.get("slug")]
    if cases:
        pages.append(("/work/", "work/index.html"))
        pages += [(f"/work/{w['slug']}", f"work/{w['slug']}.html") for w in cases]
    if works:
        pages.append(("/reels", "reels.html"))
        pages += [(f"/reels/{slugify(c)}", f"reels/{slugify(c)}.html") for c in CATEGORIES]
    return pages


def _media_keys(snap):
    keys = set()
    for section in ("works", "clients", "reviews"):
        for item in snap.get(section, []):
            for k, v in item.items():
                if k.endswith("_key") and v:
                    keys.add(v)
    return keys


def netlify_toml(api):
    connect = "'self'" + (f" {api}" if api else "")
    csp = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
           "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https:; media-src 'self' https:; "
           f"connect-src {connect}; form-action 'self' {api or ''}; frame-ancestors 'none'; base-uri 'self'; "
           "object-src 'none'").replace("  ", " ")
    return f'''# Made by `flask export-static`. Netlify publishes this folder as it is (no build step).
[build]
  publish = "."

[[headers]]
  for = "/*"
  [headers.values]
    Content-Security-Policy = "{csp}"
    X-Content-Type-Options = "nosniff"
    X-Frame-Options = "DENY"
    Referrer-Policy = "strict-origin-when-cross-origin"
    Permissions-Policy = "camera=(), microphone=(), geolocation=()"

[[headers]]
  for = "/static/*"
  [headers.values]
    Cache-Control = "public, max-age=31536000, immutable"

[[headers]]
  for = "/media/*"
  [headers.values]
    Cache-Control = "public, max-age=31536000, immutable"
'''



def headers_file(api):
    """Same headers as netlify.toml, for drag-and-drop deploys (which ignore netlify.toml)."""
    toml = netlify_toml(api)
    csp = re.search(r'Content-Security-Policy = "([^"]+)"', toml).group(1)
    return (f"/*\n  Content-Security-Policy: {csp}\n  X-Content-Type-Options: nosniff\n  X-Frame-Options: DENY\n"
            "  Referrer-Policy: strict-origin-when-cross-origin\n  Permissions-Policy: camera=(), microphone=(), geolocation=()\n"
            "/static/*\n  Cache-Control: public, max-age=31536000, immutable\n"
            "/media/*\n  Cache-Control: public, max-age=31536000, immutable\n")


def vercel_json(api):
    """The same headers for Vercel, plus addresses without .html (Netlify does that by itself)."""
    headers, source = [], None
    for line in headers_file(api).splitlines():
        if line.startswith("/"):
            source = {"source": line.replace("*", "(.*)"), "headers": []}
            headers.append(source)
        else:
            key, value = line.strip().split(": ", 1)
            source["headers"].append({"key": key, "value": value})
    return json.dumps({"$schema": "https://openapi.vercel.sh/vercel.json", "framework": None, "buildCommand": None,
                       "installCommand": None, "outputDirectory": ".", "cleanUrls": True, "headers": headers},
                      indent=2) + "\n"


def build(write, api=None, require_published=True):
    """Render every public page and hand (path, bytes) to `write`. Returns a short summary."""
    app = current_app._get_current_object()
    api = (api if api is not None else app.config.get("PUBLIC_API_URL", "")).rstrip("/")
    if api and not re.match(r"^https?://[^/\s]+$", api):
        raise ExportError("PUBLIC_API_URL must look like https://admin.example.com (no path).")
    if require_published and published_version() is None:
        raise ExportError("Nothing is published yet. Publish in the admin first.")
    snap = live_snapshot()

    old = app.config.get("PUBLIC_API_URL")
    app.config["PUBLIC_API_URL"] = api
    client = app.test_client()
    count = 0
    try:
        for url, path in _pages(snap):
            resp = client.get(url, environ_overrides=ENVIRON, headers={"User-Agent": "jupira-export"})
            if resp.status_code != 200:
                raise ExportError(f"{url} answered {resp.status_code}")
            write(path, resp.data)
            count += 1
        for name in FAVICONS:
            write(name, client.get(f"/{name}", environ_overrides=ENVIRON).data)
        resp = client.get("/__not-a-page__", environ_overrides=ENVIRON, headers={"User-Agent": "jupira-export"})
        write("404.html", resp.data)
    finally:
        app.config["PUBLIC_API_URL"] = old

    # Design files (css, js, fonts, images in /static).
    static_root = app.static_folder
    for root, _dirs, files in os.walk(static_root):
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, static_root).replace(os.sep, "/")
            with open(full, "rb") as fh:
                write(f"static/{rel}", fh.read())

    # Uploaded files the published site uses, with their small image copies.
    store = get_storage()
    n_media = 0
    # With a public bucket address the pages already point at the bucket, so nothing needs copying.
    keys = [] if getattr(store, "public_url", "") else sorted(_media_keys(snap))
    for key in keys:
        for k in [key] + [variant_key(key, w) for w in IMAGE_WIDTHS]:
            if not store.exists(k):
                continue
            with store.open(k) as fh:
                write(f"media/{k}", fh.read())
            n_media += 1

    write(f"{INDEXNOW_KEY}.txt", INDEXNOW_KEY.encode())
    write("netlify.toml", netlify_toml(api).encode())
    write("_headers", headers_file(api).encode())
    write("vercel.json", vercel_json(api).encode())
    return {"pages": count, "media": n_media, "api": api}


def export_to_folder(out):
    out = os.path.abspath(out)
    if os.path.isdir(out):
        # Only clear folders this command made before, never someone's project folder.
        if os.listdir(out) and not os.path.isfile(os.path.join(out, ".jupira-export")):
            raise ExportError(f"{out} is not empty and was not made by export-static. Pick another folder.")
        shutil.rmtree(out)
    os.makedirs(out)

    def write(path, data):
        dest = os.path.join(out, *path.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)

    summary = build(write)
    write(".jupira-export", b"Made by flask export-static. This folder is replaced on every export.\n")
    return summary


def export_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def write(path, data):
            stored = path.startswith("media/") and not path.endswith((".html", ".txt"))
            z.writestr(path, data, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
        summary = build(write)
    buf.seek(0)
    return buf, summary


def origin_of(url):
    p = urlsplit(url or "")
    return f"{p.scheme}://{p.netloc}" if p.scheme and p.netloc else ""
