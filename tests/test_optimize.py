"""Light versions of uploaded films: the job, the worker's proof of who it is, and the files it makes."""
import importlib.util
import json
import shutil
import subprocess
import time
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from jupira import deploy, optimize
from jupira.extensions import db
from jupira.models import MediaFile, SiteVersion, VideoJob, Work, utcnow
from jupira.site import publish

from .conftest import PREFIX, login
from .test_media import MP4
from .test_s3 import _jpeg, s3app  # noqa: F401 - fixture
from .test_uploads import UP, _direct

API = "https://api.jupira.example"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
REPO = "shreyysk/jupirastudio"
CLAIMS = {"repository": REPO, "event_name": "workflow_dispatch",
          "workflow_ref": f"{REPO}/.github/workflows/optimize-video.yml@refs/heads/main"}


def token(key=KEY, **changes):
    now = int(time.time())
    return jwt.encode({"iss": optimize.ISSUER, "aud": API, "iat": now, "exp": now + 300, **CLAIMS, **changes}, key, "RS256")


@pytest.fixture
def site(s3app, monkeypatch):  # noqa: F811
    app, s3, admin = s3app
    app.config["GITHUB_PUBLISH_KEY"] = "github_pat_test"
    monkeypatch.setattr(optimize, "_keys", SimpleNamespace(
        get_signing_key_from_jwt=lambda t: SimpleNamespace(key=KEY.public_key())))
    started, answer = [], {"why": ""}

    def start(workflow, inputs=None):
        started.append((workflow, inputs))
        return not answer["why"], answer["why"]
    monkeypatch.setattr(optimize, "start_workflow", start)
    c = app.test_client()
    login(c, admin)
    return SimpleNamespace(app=app, s3=s3, c=c, started=started, answer=answer)


def send(site, name="film.mov", place="video", data=MP4):
    d, key = _direct(site.app, site.s3, name=name, data=data)
    return site.c.post(f"{UP}/finish", json={"ticket": d["ticket"], "place": place}).get_json()["id"], key


def worker(site, step, body=None, job=1, auth=None):
    return site.app.test_client().post(f"/video-jobs/{job}/{step}", json=body or {},
                                       headers={"Authorization": f"Bearer {auth or token()}"})


def put_results(site, names=("main", "loop", "cover")):
    """What the worker does between "links" and "finish"."""
    data = {"main": MP4 + b"light", "loop": MP4 + b"loop", "cover": _jpeg()}
    links = worker(site, "links", {"sizes": {n: len(data[n]) for n in names}}).get_json()["links"]
    with site.app.app_context():
        job = VideoJob.query.one()
        for n in names:
            site.s3.put_object(Bucket="jupira-media", Key=getattr(job, f"{n}_key"), Body=data[n])
    return links


def use_in_work(site, fid, **more):
    return site.c.post(f"{PREFIX}/works/1/edit", data={"title": "Monsoon Letters", "category": "Micro Dramas", "sort_order": "0",
                                                       "is_published": "y", "video_pick": str(fid), **more})


def keys(site):
    return {o["Key"] for o in site.s3.list_objects_v2(Bucket="jupira-media").get("Contents", [])}


def empty_work(site):
    with site.app.app_context():
        w = db.session.get(Work, 1)
        w.preview_url = w.poster_url = w.preview_key = w.poster_key = None
        w.duration = ""
        db.session.commit()


def test_a_film_becomes_light_everywhere(site):
    empty_work(site)
    fid, original = send(site)
    assert site.started == [("optimize-video.yml", {"job": "1"})]
    use_in_work(site, fid)
    page = site.c.get(f"{PREFIX}/works/").get_data(as_text=True)
    assert "Waiting to be made light" in page and f"/files/{fid}/light" in page
    # Publishing now would show visitors the heavy original.
    page = site.c.post(f"{PREFIX}/publish", follow_redirects=True).get_data(as_text=True)
    assert "Not published yet" in page and "Monsoon Letters" in page
    with site.app.app_context():
        assert SiteVersion.query.count() == 0

    task = worker(site, "start").get_json()
    assert original in task["url"] and task["make"] == "film" and task["always_extras"] is True
    assert "Being made light" in site.c.get(f"{PREFIX}/works/1/edit").get_data(as_text=True)
    assert set(put_results(site)) == {"main", "loop", "cover"}
    assert worker(site, "finish", {"seconds": 95}).get_json() == {"ok": True}
    assert worker(site, "finish", {"seconds": 95}).get_json()["done"]  # a repeated answer changes nothing

    with site.app.app_context():
        w, mf, job = db.session.get(Work, 1), db.session.get(MediaFile, fid), VideoJob.query.one()
        assert (w.video_key, w.preview_key, w.poster_key, w.duration) == (job.main_key, job.loop_key, job.cover_key, "1:35")
        assert (mf.key, mf.original_name, mf.content_type) == (job.main_key, "film.mp4", "video/mp4")
        assert MediaFile.query.count() == 3 and f"{job.cover_key}.w480.webp" in keys(site)
    assert original not in keys(site)
    assert site.c.get(f"{PREFIX}/files/{fid}/light").get_json()["state"] == "done"
    assert "Published" in site.c.post(f"{PREFIX}/publish", follow_redirects=True).get_data(as_text=True)


def test_own_loop_and_cover_are_kept_and_a_later_pick_is_filled(site):
    with site.app.app_context():
        w = db.session.get(Work, 1)
        w.preview_url, w.poster_url, w.duration = "https://x.example/mine.mp4", "https://x.example/mine.jpg", "2:00"
        db.session.commit()
    fid, _ = send(site)
    own = {"preview_url": "https://x.example/mine.mp4", "poster_url": "https://x.example/mine.jpg", "duration": "2:00"}
    use_in_work(site, fid, **own)
    worker(site, "start")
    put_results(site)
    worker(site, "finish", {"seconds": 95})
    with site.app.app_context():
        w = db.session.get(Work, 1)
        assert (w.preview_url, w.preview_key, w.poster_key, w.duration) == (own["preview_url"], None, None, "2:00")
        second = db.session.get(Work, 2)
        second.preview_url = second.poster_url = None
        db.session.commit()
    # Another work that picks the finished film gets the loop and cover; removing the loop later is respected.
    form = {"title": "Two", "category": "Ads", "is_published": "y", "duration": ""}
    site.c.post(f"{PREFIX}/works/2/edit", data={**form, "video_pick": str(fid)})
    with site.app.app_context():
        w = db.session.get(Work, 2)
        assert w.preview_key and w.poster_key and w.duration == "1:35"
    site.c.post(f"{PREFIX}/works/2/edit", data={**form, "preview_pick": "__none__"})
    site.c.post(f"{PREFIX}/works/2/edit", data=form)
    with site.app.app_context():
        assert db.session.get(Work, 2).preview_key is None


def test_the_original_stays_while_visitors_see_it(site):
    fid, original = send(site)
    use_in_work(site, fid)
    with site.app.app_context():
        publish("too early")
    worker(site, "start")
    put_results(site)
    worker(site, "finish", {"seconds": 5})
    assert original in keys(site)
    with site.app.app_context():
        assert MediaFile.query.filter_by(key=original).one().title == "Original · film"


def test_a_light_film_is_left_alone(site):
    fid, original = send(site, "clip.mp4", place="")
    assert worker(site, "start").get_json()["always_extras"] is False
    assert worker(site, "finish", {"seconds": 8}).get_json()["ok"]
    with site.app.app_context():
        assert db.session.get(MediaFile, fid).key == original and MediaFile.query.count() == 1
    assert original in keys(site)
    assert "already light" in site.c.get(f"{PREFIX}/files/{fid}").get_data(as_text=True)


def test_ready_made_loops_need_no_job(site):
    send(site, "loop.mp4", place="preview")
    assert site.started == []
    fid, _ = send(site, "loop.mov", place="preview")
    assert len(site.started) == 1 and worker(site, "start").get_json()["make"] == "loop"


def test_failures_can_be_tried_again(site):
    site.answer["why"] = "the GitHub key is wrong or has expired"
    fid, _ = send(site)
    page = site.c.get(f"{PREFIX}/files/{fid}").get_data(as_text=True)
    assert "wrong or has expired" in page and "Try again" in page
    site.answer["why"] = ""
    site.c.post(f"{PREFIX}/files/{fid}/light")
    assert len(site.started) == 2
    worker(site, "start")
    site.c.post(f"{PREFIX}/files/{fid}/light")
    assert len(site.started) == 2  # already being made
    worker(site, "fail", {"why": "There is no picture in this file, only sound."})
    assert "only sound" in site.c.get(f"{PREFIX}/files/{fid}").get_data(as_text=True)
    site.c.post(f"{PREFIX}/files/{fid}/light")
    with site.app.app_context():
        VideoJob.query.update({"updated_at": utcnow() - timedelta(hours=1)})
        db.session.commit()
        assert optimize.not_ready() == []  # GitHub never answered, so it must not block publishing for ever
    assert "took too long" in site.c.get(f"{PREFIX}/files/{fid}").get_data(as_text=True)


def test_missing_results_change_nothing(site):
    fid, original = send(site)
    worker(site, "start")
    r = worker(site, "links", {"sizes": {"main": 10}})
    assert r.status_code == 200
    assert worker(site, "finish", {"seconds": 5}).status_code == 400
    for bad in ({}, {"other": 5}, {"main": "5"}, {"main": 0}):
        assert worker(site, "links", {"sizes": bad}).status_code == 400
    with site.app.app_context():
        assert db.session.get(MediaFile, fid).key == original


def test_a_deleted_film_ends_the_job(site):
    fid, _ = send(site)
    site.c.post(f"{PREFIX}/files/{fid}/delete")
    assert worker(site, "start").status_code == 410
    with site.app.app_context():
        assert VideoJob.query.count() == 0


@pytest.mark.parametrize("bad", [
    {"aud": "https://other.example"}, {"iss": "https://evil.example"}, {"exp": 1}, {"repository": "evil/jupirastudio"},
    {"event_name": "pull_request"}, {"workflow_ref": f"{REPO}/.github/workflows/optimize-video.yml@refs/heads/other"},
    {"workflow_ref": f"{REPO}/.github/workflows/other.yml@refs/heads/main"},
    {"key": rsa.generate_private_key(public_exponent=65537, key_size=2048)},
])
def test_only_our_own_workflow_is_let_in(site, bad):
    send(site)
    assert worker(site, "start", auth=token(**bad)).status_code == 404
    assert worker(site, "start", auth="junk").status_code == 404
    assert site.app.test_client().post("/video-jobs/1/start").status_code == 404
    assert worker(site, "start").status_code == 200


def test_big_films_only_when_they_are_made_light(site):
    big = {"name": "a.mov", "size": 3 * 10 ** 9}
    assert site.c.post(f"{UP}/start", json=big).status_code == 200
    assert "4000 MB" in site.c.post(f"{UP}/start", json={**big, "size": 5 * 10 ** 9}).get_json()["error"]
    assert "full-quality film" in site.c.get(f"{PREFIX}/works/1/edit").get_data(as_text=True)
    site.app.config["GITHUB_PUBLISH_KEY"] = ""
    assert site.c.post(f"{UP}/start", json=big).status_code == 400
    send(site)
    assert site.started == []
    assert "full-quality film" not in site.c.get(f"{PREFIX}/works/1/edit").get_data(as_text=True)


def test_the_workflow_is_started_with_the_job_number(site, monkeypatch):
    calls = []
    monkeypatch.setattr(deploy.urllib.request, "urlopen", lambda req, timeout: calls.append(req) or __import__("io").BytesIO(b""))
    with site.app.app_context():
        assert deploy.start_workflow("optimize-video.yml", {"job": "7"}) == (True, "")
    assert json.loads(calls[0].data) == {"ref": "main", "inputs": {"job": "7"}}


# ---------- the worker's own part ----------

@pytest.fixture(scope="module")
def worker_script():
    path = Path(__file__).parent.parent / "scripts" / "optimize_video.py"
    spec = importlib.util.spec_from_file_location("optimize_video", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")


def film(path, *codec, size="2560x1440", seconds=20, sound=True):
    """Black, then a moving test picture, then black again."""
    tone = ["-f", "lavfi", "-i", f"sine=d={seconds}"] if sound else []
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=12:d={seconds}", *tone, "-vf",
                    f"fade=in:0:36,fade=out:{seconds * 12 - 36}:36", *codec, "-metadata", "location=+12.9+77.6/", "-y", str(path)],
                   check=True)
    return path


@needs_ffmpeg
def test_worker_makes_all_three(worker_script, tmp_path):
    src = film(tmp_path / "source", "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error", "-f", "mov")
    files, seconds = worker_script.make(src, tmp_path, False, False)
    main, loop = worker_script.probe(files["main"]), worker_script.probe(files["loop"])
    assert seconds == 20 and set(files) == {"main", "loop", "cover"}
    assert (main["video"]["width"], main["video"]["height"], main["audio"]["codec_name"]) == (1920, 1080, "aac")
    assert worker_script.plays_well(main, 1920, 8.5) and worker_script.quick_start(files["main"])
    assert b"+12.9" not in files["main"].read_bytes()  # the place of filming is not published
    assert loop["video"]["width"] == 960 and loop["audio"] is None and round(loop["seconds"]) == 8
    assert not any(worker_script.dull(s) for s in worker_script.samples(files["loop"], 8))
    from PIL import Image
    with Image.open(files["cover"]) as im:
        assert im.size == (1920, 1080) and im.convert("L").resize((1, 1)).getpixel((0, 0)) > 40


@needs_ffmpeg
def test_worker_leaves_light_films_alone(worker_script, tmp_path):
    x264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    fast = film(tmp_path / "a", *x264, "-movflags", "+faststart", "-f", "mp4", size="640x360", seconds=8)
    assert worker_script.make(fast, tmp_path, False, False) == ({}, 8)
    assert set(worker_script.make(fast, tmp_path, False, True)[0]) == {"loop", "cover"}
    # Right inside, wrong box: repacked, not encoded again.
    for n, box in enumerate((["-f", "mp4"], ["-movflags", "+faststart", "-f", "mov"])):
        files, _ = worker_script.make(film(tmp_path / f"b{n}", *x264, *box, size="640x360", seconds=8), tmp_path, False, False)
        assert set(files) == {"main"} and worker_script.quick_start(files["main"])
    # A heavy file sent as the loop comes back silent and small.
    files, _ = worker_script.make(film(tmp_path / "c", *x264, "-f", "mp4", seconds=8), tmp_path, True, False)
    info = worker_script.probe(files["main"])
    assert info["video"]["width"] == 960 and info["audio"] is None


@needs_ffmpeg
def test_worker_explains_files_it_cannot_use(worker_script, tmp_path):
    (tmp_path / "junk").write_bytes(MP4)
    with pytest.raises(worker_script.Stop, match="damaged"):
        worker_script.probe(tmp_path / "junk")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", "-f", "mp4", str(tmp_path / "sound")], check=True)
    with pytest.raises(worker_script.Stop, match="only sound"):
        worker_script.probe(tmp_path / "sound")
