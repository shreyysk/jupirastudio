import re

from jupira.models import Client, MediaFile, Review, Work
from jupira.site import publish

from .conftest import PREFIX


def run(app, *args):
    return app.test_cli_runner().invoke(args=["sample-content", *args]).output


def test_samples_load_into_the_draft_only_and_come_out_again(app, logged_in):
    with app.app_context():
        publish("before")
        before = [m.query.count() for m in (Work, Client, Review)]
    assert "added to the draft" in run(app)
    assert "Already there" in run(app)
    with app.app_context():
        assert Work.query.filter(Work.title.startswith("Sample · ")).count() == 8
        assert MediaFile.query.count() == 17
    assert "Sample · Neon Waves" not in logged_in.get("/").get_data(as_text=True)
    assert "Sample · Neon Waves" in logged_in.get(f"{PREFIX}/preview/site").get_data(as_text=True)
    assert "Removed 14 items" in run(app, "--remove")
    with app.app_context():
        assert [m.query.count() for m in (Work, Client, Review)] == before
        assert MediaFile.query.count() == 0


def test_removing_samples_keeps_files_the_live_site_or_other_items_use(app, logged_in):
    run(app)
    with app.app_context():
        publish("with samples")
    assert "Publish, then run this again" in run(app, "--remove")
    page = logged_in.get("/").get_data(as_text=True)
    media = re.search(r'data-src="(/media/[^"]+)"', page).group(1)
    assert logged_in.get(media).status_code == 200
    with app.app_context():
        kept = MediaFile.query.filter_by(original_name="jupira-sample-song.jpg").one()
        key, w = kept.key, Work.query.first()
        w.poster_key = key
        from jupira.extensions import db
        db.session.commit()
        publish("without samples")
    run(app, "--remove")
    with app.app_context():
        assert [m.key for m in MediaFile.query.all()] == [key]
