"""Wait until the admin server runs a commit, or a newer one. Used by the "Publish site" workflow after a merge.

    python scripts/wait_for_deploy.py https://api.example.com COMMIT

Needs Python and git, inside a checkout with its full history.
"""
import json
import subprocess
import sys
import time
import urllib.request

TRIES, WAIT = 40, 30  # 20 minutes; the server answers this page 60 times an hour


def live_commit(server):
    """The commit the server was built from, or "" while it is asleep, restarting or too old to say."""
    try:
        req = urllib.request.Request(f"{server.rstrip('/')}/site-feed/version",
                                     headers={"User-Agent": "jupira-publish-bot"})
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read()).get("commit") or ""
    except (OSError, ValueError) as e:
        print(f"No answer yet: {e}")
        return ""


def includes(live, wanted):
    if live == wanted:
        return True
    if not live or live.startswith("-"):
        return False
    subprocess.run(["git", "fetch", "--quiet", "origin", "main"], check=False)
    return subprocess.run(["git", "merge-base", "--is-ancestor", wanted, live],
                          check=False, stderr=subprocess.DEVNULL).returncode == 0


def main(server, wanted):
    for n in range(TRIES):
        live = live_commit(server)
        if includes(live, wanted):
            print(f"The server runs {live[:7]}, which has this change.")
            return
        print(f"Waiting for {wanted[:7]}; the server runs {live[:7] or 'an unknown version'}.", flush=True)
        if n < TRIES - 1:
            time.sleep(WAIT)
    sys.exit("::error::The server did not get this change in time, so the public site was not updated. Look at "
             "Render > jupira-api > Events. When the deploy works, run this workflow by hand.")


if __name__ == "__main__":
    main(*sys.argv[1:3])
