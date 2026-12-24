import io
import json
from pathlib import Path

from PIL import Image

from jupira.content import save_setting
from jupira.extensions import db
from jupira.models import Review, MediaFile, Work

from .conftest import PREFIX


def _png(w=2000, h=1200):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 90, 60)).save(buf, "PNG")
    return buf.getvalue()


def test_case_study_page(app, logged_in):
    resp = logged_in.post(f"{PREFIX}/works/1/edit", data={
        "title": "Monsoon Letters", "category": "Micro Dramas", "sort_order": "0", "is_published": "y",
        "has_case_study": "y", "slug": "", "summary": "Letters in the rain.", "challenge": "A *hard* brief",
        "credits": "Director: Asha\nEdit: Jupira", "tags": "Drama, Rain"})
    assert resp.status_code == 302
    with app.app_context():
        slug = db.session.get(Work, 1).slug
    assert slug == "monsoon-letters"
    page = logged_in.get(f"/work/{slug}")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "Letters in the rain." in html and '<em class="hl">hard</em>' in html and "Asha" in html
    assert "Monsoon Letters" in logged_in.get("/work/").get_data(as_text=True)
    # Works without a case study have no page.
    with app.app_context():
        other = db.session.get(Work, 2).slug
    assert logged_in.get(f"/work/{other}").status_code == 404
    # The homepage tells the grid where the case study lives.
    assert f"/work/{slug}" in logged_in.get("/").get_data(as_text=True)


def test_duplicate_slugs_get_a_number(app, logged_in):
    for _ in range(2):
        logged_in.post(f"{PREFIX}/works/new", data={"title": "Same Name", "category": "Ads", "sort_order": "0"})
    with app.app_context():
        slugs = sorted(w.slug for w in Work.query.filter_by(title="Same Name"))
    assert slugs == ["same-name", "same-name-2"]


def test_reels_page(client):
    resp = client.get("/reels?cat=Songs")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200 and "Neon Raga" in html and "Monsoon Letters" not in html


def test_image_upload_makes_small_copies(app, logged_in):
    logged_in.post(f"{PREFIX}/files/", data={"files": (io.BytesIO(_png()), "big.png")}, content_type="multipart/form-data")
    with app.app_context():
        key = MediaFile.query.one().key
    resp = logged_in.get(f"/media/{key}.w480.webp")
    assert resp.status_code == 200 and resp.headers["Content-Type"] == "image/webp"
    assert Image.open(io.BytesIO(resp.data)).width == 480
    assert logged_in.get(f"/media/{key}.w999.webp").status_code == 404


def test_theme_modes(app, client):
    assert 'data-theme="dark"' in client.get("/").get_data(as_text=True)
    with app.app_context():
        save_setting("theme_mode", "visitor")
        db.session.commit()
    html = client.get("/").get_data(as_text=True)
    assert 'data-theme-mode="visitor"' in html and 'id="themeBtn"' in html


def test_static_files_are_versioned(client):
    html = client.get("/").get_data(as_text=True)
    assert "/static/css/site.css?v=" in html and "/static/js/site.js?v=" in html


def test_opening_and_new_logo(client):
    home = client.get("/").get_data(as_text=True)
    assert '<body class="intro">' in home and 'class="sky"' in home and "data-skip" not in home
    nav = home[home.index('<nav id="nav">'):home.index("</nav>")]
    assert "img/logo-dark.svg" in nav and "img/logo-light.svg" in nav and "JUPIRA" not in nav
    # the opening needs the header's logo, and starts before the rest of the page
    assert home.index("</nav>") < home.index("js/intro.js") < home.index('id="headline"') < home.index("js/site.js")
    for name in ("js/intro.js", "img/logo-dark.svg", "img/logo-light.svg"):
        assert client.get(f"/static/{name}").status_code == 200


def test_every_page_starts_with_the_opening(app, client):
    from jupira.models import Work
    from jupira.site import publish
    with app.app_context():
        w = Work.query.filter_by(category="Songs").first()
        w.has_case_study, w.slug = True, "a-story"
        db.session.commit()
        publish("story")
    for url in ("/reels", "/reels/songs", "/work/", "/work/a-story"):
        page = client.get(url).get_data(as_text=True)
        body = page[page.index("<body"):].split(">", 1)[0]
        assert "intro" in body and "ready" not in body and "data-skip" not in page, url
        assert page.index('id="intro"') < page.index("</nav>") < page.index("js/intro.js"), url


def test_logo_for_google_has_a_fixed_address(client):
    html = client.get("/").get_data(as_text=True)
    assert html.index('href="/favicon.ico"') < html.index('href="/favicon.png"') < html.index("img/icon.svg")
    assert client.get("/favicon.ico").data[:4] == b"\0\0\1\0" and client.get("/favicon.png").data[:4] == b"\x89PNG"


def test_opening_is_skipped_in_the_admin_preview(logged_in):
    assert "data-skip" in logged_in.get(f"{PREFIX}/preview/site").get_data(as_text=True)


def test_type_buttons_have_what_the_planets_need(app, client, logged_in):
    logged_in.post(f"{PREFIX}/works/new", data={
        "title": "Planet Film", "category": "Songs", "sort_order": "0", "is_published": "y",
        "video_url": "https://v.example/full.mp4", "preview_url": "https://v.example/loop.mp4", "poster_url": "https://v.example/p.jpg"})
    logged_in.post(f"{PREFIX}/publish")
    html = client.get("/").get_data(as_text=True)
    data = json.loads(html.split('id="page-data">')[1].split("</script>")[0])
    film = next(v for v in data["videos"] if v["title"] == "Planet Film")
    assert (film["src"], film["loop"], film["poster"]) == (
        "https://v.example/full.mp4", "https://v.example/loop.mp4", "https://v.example/p.jpg")
    assert html.index("js/space.js") < html.index("js/site.js")


def test_every_visible_review_reaches_the_homepage(app, logged_in):
    with app.app_context():
        Review.query.delete()
        db.session.add_all([Review(quote="Lovely work.", author="Asha", role="Ad film"),
                            Review(quote="word " * 80, author="Ben"),
                            Review(quote="Hidden words.", author="Cy", is_visible=False)])
        db.session.commit()
    html = logged_in.get(f"{PREFIX}/preview/site").get_data(as_text=True)
    assert "Lovely work." in html and "Asha" in html and "Hidden words." not in html
    assert html.count('class="rv rv-up"') == 2 and html.count('class="t long"') == 1
    assert "js/reviews.js" in html


def test_animations_ignore_the_reduce_motion_setting(app):
    static = Path(app.static_folder)
    public = [f for f in [*static.glob("js/*.js"), *static.glob("css/*.css")] if f.name != "admin.css"]
    assert len(public) > 5
    assert [f.name for f in public if "(prefers-reduced-motion" in f.read_text(encoding="utf-8")] == []


def test_phones_keep_wide_films_wide(app):
    css = Path(app.static_folder, "css")
    phone = css.joinpath("site.css").read_text(encoding="utf-8").split("/* mobile */")[1].split("}")[0]
    width, height = (int(phone.split(name)[1].split("px")[0]) for name in ("--tileW:", "--tileH:"))
    assert width / height > 1.7
    assert "(orientation:portrait){.reel video:not(.tall)" in css.joinpath("pages.css").read_text(encoding="utf-8")


def test_steps_have_what_the_little_planets_need(client):
    html = client.get("/").get_data(as_text=True)
    # the icon of a step chooses its little scene in steps.js
    for icon in ("idea", "board", "draft", "fix", "final"):
        assert f'class="step" data-icon="{icon}"' in html
    assert "js/steps.js" in html and "js/night.js" in html


def test_the_night_sky_is_on_the_work_pages_but_not_over_the_films(client):
    assert "js/night.js" in client.get("/work/").get_data(as_text=True)
    assert "js/night.js" not in client.get("/reels").get_data(as_text=True)


def test_visitors_stay_on_the_page_they_opened(client):
    """Sending Google's visitors to the homepage by itself is against its rules. A small card offers it instead."""
    assert "location.replace" not in client.get("/static/js/intro.js").get_data(as_text=True)
    page = client.get("/reels/ads").get_data(as_text=True)
    card = page.split('id="homeCard"')[1].split("</aside>")[0]
    assert card.split(">")[0].endswith(" hidden") and 'href="/"' in card and "Stay here" in card
    assert 'id="homeCard"' not in client.get("/").get_data(as_text=True)
    assert 'content="noindex"' not in page
