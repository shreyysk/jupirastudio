"""Publish in the admin starts the GitHub workflow that updates the public site."""
import importlib.util
import io
import json
import subprocess
import urllib.error
from pathlib import Path

import pytest

from jupira import deploy
from jupira.extensions import db
from jupira.models import AdminUser, SiteVersion
from jupira.security import hash_password

from .conftest import PASSWORD, login, make_app


@pytest.fixture()
def site(tmp_path, monkeypatch):
    app = make_app(UPLOAD_FOLDER=str(tmp_path / "u"), PUBLIC_API_URL="https://api.example.com",
                   GITHUB_PUBLISH_KEY="github_pat_test")
    calls, answer = [], {"error": None}

    def fake(req, timeout):
        calls.append(req)
        if answer["error"]:
            raise answer["error"]
        return io.BytesIO(b"")

    monkeypatch.setattr(deploy.urllib.request, "urlopen", fake)
    c = app.test_client()
    with app.app_context():
        db.session.add(AdminUser(username="boss", email="boss@example.com", password_hash=hash_password(PASSWORD)))
        db.session.commit()
    assert login(c, {"username": "boss"}).status_code == 302
    return app, c, calls, answer


def publish(c):
    return c.post("/studio-door-test/publish", follow_redirects=True).get_data(as_text=True)


def test_publish_starts_the_site_update(site):
    app, c, calls, _ = site
    page = publish(c)
    assert "The public site is updating" in page
    req = calls[0]
    assert req.full_url == ("https://api.github.com/repos/shreyysk/jupirastudio/actions/workflows/"
                            "publish-site.yml/dispatches")
    assert req.get_method() == "POST" and json.loads(req.data) == {"ref": "main"}
    assert req.get_header("Authorization") == "Bearer github_pat_test"
    with app.app_context():
        vid = db.session.query(SiteVersion.id).order_by(SiteVersion.id).first()[0]
    c.post(f"/studio-door-test/versions/{vid}/publish")
    assert len(calls) == 2


@pytest.mark.parametrize("error, words", [
    (urllib.error.HTTPError("u", 401, "no", {}, None), "wrong or has expired"),
    (urllib.error.HTTPError("u", 403, "no", {}, None), "may not start workflows"),
    (urllib.error.HTTPError("u", 404, "no", {}, None), "no access to the repository"),
    (urllib.error.URLError("down"), "could not be reached"),
    (TimeoutError(), "could not be reached"),
])
def test_publishing_still_works_when_github_does_not(site, error, words):
    app, c, _, answer = site
    with app.app_context():
        before = SiteVersion.query.count()
    answer["error"] = error
    page = publish(c)
    assert words in page and "Run workflow" in page and "github_pat_test" not in page
    with app.app_context():
        assert SiteVersion.query.count() == before + 1


def test_no_key_or_no_static_copy_asks_nothing(site):
    app, c, calls, _ = site
    app.config["GITHUB_PUBLISH_KEY"] = ""
    assert "Run workflow" in publish(c)
    app.config["PUBLIC_API_URL"] = ""
    assert "It is now live." in publish(c)
    assert calls == []


def test_public_site_can_be_updated_with_nothing_to_publish(site):
    app, c, calls, _ = site
    page = publish(c)
    assert "Update public site" in page and ">Publish</button>" not in page
    with app.app_context():
        before = SiteVersion.query.count()
    page = c.post("/studio-door-test/update-public-site", follow_redirects=True).get_data(as_text=True)
    assert "The public site is updating" in page and len(calls) == 2
    with app.app_context():
        assert SiteVersion.query.count() == before
    app.config["PUBLIC_API_URL"] = ""
    assert "Update public site" not in c.get("/studio-door-test/").get_data(as_text=True)


def test_server_tells_which_commit_it_runs(site):
    app, c, _, _ = site
    publish(c)
    app.config["GIT_COMMIT"] = "abc123"
    assert c.get("/site-feed/version").get_json()["commit"] == "abc123"


def test_waiting_for_a_deploy(tmp_path, monkeypatch, capsys):
    path = Path(__file__).parent.parent / "scripts" / "wait_for_deploy.py"
    spec = importlib.util.spec_from_file_location("wait_for_deploy", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    commits = []
    for n in range(3):
        git("commit", "-q", "--allow-empty", "-m", str(n))
        commits.append(git("rev-parse", "HEAD"))
    old, wanted, newer = commits
    assert mod.includes(wanted, wanted) and mod.includes(newer, wanted)
    assert not mod.includes(old, wanted) and not mod.includes("", wanted) and not mod.includes("0" * 40, wanted)

    slept, answers = [], iter(["", old, newer])
    monkeypatch.setattr(mod.time, "sleep", slept.append)
    monkeypatch.setattr(mod, "live_commit", lambda server: next(answers))
    mod.main("https://api.example.com", wanted)
    assert len(slept) == 2 and "has this change" in capsys.readouterr().out
    monkeypatch.setattr(mod, "live_commit", lambda server: old)
    with pytest.raises(SystemExit, match="did not get this change"):
        mod.main("https://api.example.com", wanted)
