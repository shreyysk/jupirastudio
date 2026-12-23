"""Fetch the published site from the admin server into a folder, if it changed. Used by the "Publish site" workflow.

    python scripts/pull_site.py https://api.example.com site

Needs only Python. The old folder is replaced only after the new files are complete and look right.
"""
import io
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile

MARKER = ".jupira-export"
MUST_HAVE = ("index.html", "404.html", "_headers", "static/css/site.css", "static/js/site.js")


def get(url, tries=6, wait=20):
    """The free server may be asleep and needs about a minute to wake, so be patient."""
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "jupira-publish-bot"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), r.headers
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None, None  # this server does not have the site feed yet
            error = e
        except (urllib.error.URLError, OSError) as e:
            error = e
        if n < tries - 1:
            time.sleep(wait)
    sys.exit(f"::error::{url} did not answer: {error}")


def current(folder):
    try:
        with open(os.path.join(folder, MARKER), encoding="utf-8") as fh:
            return next((line.split(":", 1)[1].strip() for line in fh if line.startswith("version:")), None)
    except FileNotFoundError:
        return None


def main(server, folder):
    body, _ = get(f"{server.rstrip('/')}/site-feed/version")
    if body is None:
        print("::warning::The admin server has no site feed yet. Deploy the newest version there first.")
        return
    version = json.loads(body)["version"]
    if version == current(folder):
        print("Already up to date.")
        return
    body, headers = get(f"{server.rstrip('/')}/site-feed/site.zip")
    if body is None:
        sys.exit("::error::The server gave a version but no files.")
    version = headers.get("X-Site-Version") or version

    fresh = os.path.abspath(folder) + ".new"
    shutil.rmtree(fresh, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        names = z.namelist()
        if any(n.startswith(("/", "\\")) or ".." in n.split("/") for n in names):
            sys.exit("::error::Unexpected file names in the site.")
        missing = [n for n in MUST_HAVE if n not in names]
        if missing or z.testzip():
            sys.exit(f"::error::The site is incomplete, so nothing was changed. Missing: {missing}")
        z.extractall(fresh)
    with open(os.path.join(fresh, MARKER), "w", encoding="utf-8") as fh:
        fh.write(f"Made by flask export-static. This folder is replaced on every export.\nversion: {version}\n")
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(fresh, folder)
    print(f"Updated to {version}.")


if __name__ == "__main__":
    main(*sys.argv[1:3])
