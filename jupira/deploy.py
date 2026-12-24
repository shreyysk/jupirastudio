"""Starts GitHub workflows: "Publish site", which copies the published pages to the public site, and others.

"Publish site" also runs on a schedule, but GitHub may start scheduled runs hours late or skip them.
"""
import json
import urllib.error
import urllib.request

from flask import current_app

WORKFLOW = "publish-site.yml"
BY_HAND = "To put it online now, open GitHub, then Actions, Publish site, Run workflow."


def start_workflow(workflow, inputs=None):
    """Start a workflow of this repository on main. Returns (started, why not)."""
    key, repo = current_app.config["GITHUB_PUBLISH_KEY"], current_app.config["GITHUB_REPO"]
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches",
        data=json.dumps({"ref": "main", **({"inputs": inputs} if inputs else {})}).encode(), method="POST", headers={
            "Authorization": f"Bearer {key}", "Accept": "application/vnd.github+json",
            "Content-Type": "application/json", "User-Agent": "jupira-studio"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True, ""
    except urllib.error.HTTPError as e:
        current_app.logger.warning("GitHub refused to start %s: %s", workflow, e.code)
        return False, {401: "the GitHub key is wrong or has expired", 403: "the GitHub key may not start workflows",
                       404: "the GitHub key has no access to the repository"}.get(e.code, f"GitHub answered {e.code}")
    except (OSError, ValueError) as e:  # ValueError: a key with characters that can't be sent
        current_app.logger.warning("Could not reach GitHub to start %s: %s", workflow, type(e).__name__)
        return False, "GitHub could not be reached"


def start_site_update():
    """Ask GitHub to update the public site. Returns (started, a sentence for the admin)."""
    if not current_app.config["GITHUB_PUBLISH_KEY"]:
        return False, f"The public site updates on GitHub's schedule, which can be hours late. {BY_HAND}"
    started, why = start_workflow(WORKFLOW)
    if started:
        return True, "The public site is updating and should show it in a few minutes."
    return False, f"But the public site was not told to update: {why}. {BY_HAND}"
