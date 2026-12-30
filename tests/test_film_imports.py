"""Films that the "Import films" workflow puts on the site without an admin signing in."""
import pytest

from jupira import deploy
from jupira.extensions import db
from jupira.models import MediaFile, Work
from jupira.site import has_unpublished_changes, live_snapshot, publish

from .test_media import MP4
from .test_optimize import REPO, keys, site, token  # noqa: F401 - fixture
from .test_s3 import _jpeg, s3app  # noqa: F401 - fixture

OURS = {"workflow_ref": f"{REPO}/.github/workflows/import-films.yml@refs/heads/main"}


def call(site, step, body=None, **claims):  # noqa: F811
    return site.app.test_client().post(f"/film-imports/{step}", json=body or {},
                                       headers={"Authorization": f"Bearer {token(**{**OURS, **claims})}"})


def send(site, title="Yellow Eyes", category="AI Films", arrive=True):  # noqa: F811
    data = {"main": MP4 + title.encode(), "loop": MP4 + b"loop", "cover": _jpeg()}
    before = keys(site)
    a = call(site, "links", {"sizes": {n: len(d) for n, d in data.items()}}).get_json()
    assert keys(site) == before
    if arrive:
        for n, d in data.items():
            key = a["links"][n]["url"].split("?")[0].split("/", 3)[3].removeprefix("jupira-media/")
            site.s3.put_object(Bucket="jupira-media", Key=key, Body=d)
    return {"ticket": a["ticket"], "title": title, "category": category, "seconds": 83}


def test_new_and_updated_works_go_live_and_other_drafts_do_not(site, monkeypatch):  # noqa: F811
    monkeypatch.setattr(deploy, "start_workflow", lambda *a, **k: (True, ""))
    with site.app.app_context():
        publish("before")
        db.session.get(Work, 2).title = "Half-finished edit"
        db.session.commit()
        old, count = db.session.get(Work, 1).title, Work.query.count()
        category = db.session.get(Work, 1).category
    body = send(site)
    new = call(site, "finish", body).get_json()["id"]
    assert call(site, "finish", body).get_json()["id"] == new  # a repeated answer changes nothing
    assert call(site, "finish", send(site, title=old.upper(), category="Others")).get_json()["id"] == 1
    with site.app.app_context():
        assert Work.query.count() == count + 1 and MediaFile.query.count() == 6
        w, first = db.session.get(Work, new), db.session.get(Work, 1)
        assert (w.title, w.category, w.duration, w.slug, w.is_published) == ("Yellow Eyes", "AI Films", "1:23", "yellow-eyes", True)
        assert f"{w.poster_key}.w480.webp" in keys(site)
        assert (first.title, first.category) == (old, category) and first.video_key and not first.video_url
        assert all(w["title"] != "Yellow Eyes" for w in live_snapshot()["works"])  # still a draft
        gone = db.session.get(Work, 3).title
    assert call(site, "publish", {"ids": [new, 1], "hide": ["No such work"]}).status_code == 400
    assert call(site, "publish", {"ids": [new, 1], "hide": [gone]}).get_json() == {"ok": True, "site_update": True}
    with site.app.app_context():
        live = {w["id"]: w for w in live_snapshot()["works"]}
        assert live[new]["video_key"] and live[1]["video_key"] and live[2]["title"] != "Half-finished edit"
        assert live_snapshot()["works"][-1]["id"] == new
        assert live[3]["is_published"] is False and db.session.get(Work, 3).is_published is False
        assert db.session.get(Work, 2).title == "Half-finished edit" and has_unpublished_changes()


def test_bad_or_missing_files_change_nothing(site):  # noqa: F811
    with site.app.app_context():
        count = Work.query.count()
    for body in ({}, {"sizes": {"main": 5}}, {"sizes": {"main": 5, "loop": 5, "cover": "5"}}, {"sizes": {"main": 0, "loop": 1, "cover": 1}}):
        assert call(site, "links", body).status_code == 400
    assert call(site, "finish", send(site, arrive=False)).status_code == 400
    good = send(site)
    for bad in ({"ticket": "x"}, {"title": " "}, {"title": 5}, {"category": "Nope"}, {"seconds": "83"}, {"title": "x" * 121}):
        assert call(site, "finish", {**good, **bad}).status_code == 400
    assert call(site, "publish", {"ids": [1]}).status_code == 400  # nothing has ever been published
    with site.app.app_context():
        publish("before")
    for ids in (None, [], ["1"], [9999]):
        assert call(site, "publish", {"ids": ids}).status_code == 400
    with site.app.app_context():
        assert Work.query.count() == count and MediaFile.query.count() == 0


@pytest.mark.parametrize("bad", [
    {"workflow_ref": f"{REPO}/.github/workflows/optimize-video.yml@refs/heads/main"},
    {"workflow_ref": f"{REPO}/.github/workflows/import-films.yml@refs/heads/other"},
    {"repository": "evil/jupirastudio"}, {"event_name": "pull_request"}, {"exp": 1},
])
def test_only_the_import_workflow_is_let_in(site, bad):  # noqa: F811
    for step in ("links", "finish", "publish"):
        assert call(site, step, **bad).status_code == 404
    assert site.app.test_client().post("/film-imports/links").status_code == 404
