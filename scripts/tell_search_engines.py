"""Tell Bing (and Yandex, Naver, Seznam) which pages changed, through IndexNow. Used by the "Publish site" workflow.

    python scripts/tell_search_engines.py site

Needs Python and git, inside a checkout of the publish commit and the one before it. Google does not use IndexNow:
it reads the sitemap. The key is not a secret; its file on the site proves that the message comes from the site.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlsplit

ENDPOINT = "https://api.indexnow.org/indexnow"
FIRST_WAIT, TRIES, WAIT = 120, 16, 30  # Cloudflare Pages needs a few minutes to put a commit online


def find_key(folder):
    """The key is the name of the one file like 0123….txt, and also what is in it."""
    return next((n[:-4] for n in sorted(os.listdir(folder)) if re.fullmatch(r"[0-9a-f]{32}\.txt", n)), None)


def page_file(url):
    """https://x.in/reels/ads is made from reels/ads.html, and an address ending in / from its index.html."""
    path = urlsplit(url).path.lstrip("/")
    return path + "index.html" if path == "" or path.endswith("/") else path + ".html"


def changed_urls(folder, changed, key):
    """Addresses in the sitemap whose page changed; all of them the first time, when the key itself is new."""
    with open(os.path.join(folder, "sitemap.xml"), encoding="utf-8") as fh:
        urls = re.findall(r"<loc>([^<]+)</loc>", fh.read())
    if f"{key}.txt" in changed:
        return urls
    return [u for u in urls if page_file(u) in changed]


def git_changes(folder):
    out = subprocess.run(["git", "diff", "--name-only", "--relative", "HEAD~1", "HEAD"], cwd=folder,
                         capture_output=True, text=True, check=True).stdout
    return set(out.splitlines())


def key_is_live(origin, key):
    try:
        req = urllib.request.Request(f"{origin}/{key}.txt", headers={"User-Agent": "jupira-publish-bot"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace").strip() == key
    except OSError as e:
        print(f"Not online yet: {e}")
        return False


def send(origin, key, urls):
    body = json.dumps({"host": urlsplit(origin).netloc, "key": key, "keyLocation": f"{origin}/{key}.txt",
                       "urlList": urls}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json; charset=utf-8",
                                                               "User-Agent": "jupira-publish-bot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status


def main(folder):
    key = find_key(folder)
    if not key:
        print("The site has no IndexNow key yet.")
        return
    urls = changed_urls(folder, git_changes(folder), key)
    if not urls:
        print("No page in the sitemap changed.")
        return
    parts = urlsplit(urls[0])
    origin = f"{parts.scheme}://{parts.netloc}"
    time.sleep(FIRST_WAIT)
    for n in range(TRIES):
        if key_is_live(origin, key):
            break
        if n < TRIES - 1:
            time.sleep(WAIT)
    else:
        sys.exit(f"::error::{origin}/{key}.txt did not come online, so the search engines were not told.")
    try:
        status = send(origin, key, urls)
    except OSError as e:
        sys.exit(f"::error::IndexNow did not accept the pages: {e}")
    print(f"Told the search engines about {len(urls)} pages (answer {status}):", *urls, sep="\n")


if __name__ == "__main__":
    main(sys.argv[1])
