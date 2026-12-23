"""Starts the "Publish site" GitHub workflow, which copies the published pages to the public site.

The workflow also runs on a schedule, but GitHub may start scheduled runs hours late or skip them.
"""
import json
import urllib.error
import urllib.request

from flask import current_app

WORKFLOW = "publish-site.yml"
BY_HAND = "To put it online now, open GitHub, then Actions, Publish site, Run workflow."


def start_site_update():
    """Ask GitHub to update the public site. Returns (started, a sentence for the admin)."""
    key, repo = current_app.config["GITHUB_PUBLISH_KEY"], current_app.config["GITHUB_REPO"]
    if not key:
        return False, f"The public site updates on GitHub's schedule, which can be hours late. {BY_HAND}"
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/dispatches",
        data=json.dumps({"ref": "main"}).encode(), method="POST", headers={
            "Authorization": f"Bearer {key}", "Accept": "application/vnd.github+json",
            "Content-Type": "application/json", "User-Agent": "jupira-studio"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True, "The public site is updating and should show it in a few minutes."
    except urllib.error.HTTPError as e:
        current_app.logger.warning("GitHub refused to start the site update: %s", e.code)
        why = {401: "the GitHub key is wrong or has expired", 403: "the GitHub key may not start workflows",
               404: "the GitHub key has no access to the repository"}.get(e.code, f"GitHub answered {e.code}")
    except (OSError, ValueError) as e:  # ValueError: a key with characters that can't be sent
        current_app.logger.warning("Could not reach GitHub to start the site update: %s", type(e).__name__)
        why = "GitHub could not be reached"
    return False, f"But the public site was not told to update: {why}. {BY_HAND}"
