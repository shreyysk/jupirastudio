"""Labelled sample content with real pictures and moving videos, for checking how the site looks.

Loaded and removed from the admin's Overview page, or with `flask sample-content [--remove]`.
Only the draft changes; visitors see nothing until someone publishes. An item counts as sample
content while its name starts with "Sample · ", so renaming one keeps it as your own.
"""
import os

from sqlalchemy import func
from werkzeug.datastructures import FileStorage

from .extensions import db
from .media import delete_media, save_upload, usage_map
from .models import Client, MediaFile, Review, Work
from .site import live_snapshot, published_version
from .text import slugify

MARK = "Sample · "
FILE_MARK = "jupira-sample-"
FOLDER = os.path.join(os.path.dirname(__file__), "sample_media")

# title, category, length, scene
WORKS = [
    ("Neon Waves", "Songs", "3:24", "song"),
    ("City in the Rain", "Micro Dramas", "1:45", "rain"),
    ("Orbit Perfume", "Ads", "0:30", "orb"),
    ("Endless Hall", "3D", "0:50", "tunnel"),
    ("The Last Sunset", "AI Films", "2:10", "dunes"),
    ("Silk and Gold", "Others", "1:05", "silk"),
    ("Night Drive", "Songs", "2:58", "rain"),
    ("Desert Launch", "Ads", "0:45", "dunes"),
]
CLIENTS = [("Client One", "logo1"), ("Client Two", "logo2"), ("Client Three", None)]
REVIEWS = [
    ("This is a sample review. A real client's words about working with the studio go here.", "Reviewer One", "person1"),
    ("A longer sample review, to see how the card grows when somebody has more to say about the idea, the "
     "drafts and the final film.", "Reviewer Two", "person2"),
    ("Short sample review.", "Reviewer Three", "person3"),
]
CASE = {
    "summary": "Sample case study. A sentence or two about what this film is and who it was made for.",
    "challenge": "Sample text. What the client came with: the story, the audience, the deadline and what had to "
                 "happen after people watched it.",
    "approach": "Sample text. How the studio worked on it: the first idea, the storyboard, the look, the sound and "
                "the changes made along the way.",
    "result": "Sample text. What was delivered and what it did for the client.",
    "credits": "Director: Sample Name\nEditor: Sample Name\nMusic: Sample Name",
    "tags": "sample, storyboard, colour",
}


def _items():
    return [(Work, Work.title), (Client, Client.name), (Review, Review.author)]


def _files():
    return MediaFile.query.filter(MediaFile.original_name.startswith(FILE_MARK, autoescape=True)).all()


def sample_state():
    """What the Overview page needs: is sample content in the draft, and are only its files left?"""
    loaded = any(model.query.filter(col.startswith(MARK, autoescape=True)).first() for model, col in _items())
    return {"loaded": loaded, "files": bool(_files())}


def load_samples():
    """Add the sample items to the draft, first in their lists. Returns False if they are already there."""
    if sample_state()["loaded"]:
        return False
    keys = {}

    def key(name):
        if name and name not in keys:
            with open(os.path.join(FOLDER, FILE_MARK + name), "rb") as fh:
                keys[name] = save_upload(FileStorage(fh, filename=FILE_MARK + name)).key
        return keys.get(name)

    def first(model, n):
        return (db.session.query(func.min(model.sort_order)).scalar() or 0) - n

    start = first(Work, len(WORKS))
    for i, (title, cat, length, scene) in enumerate(WORKS):
        slug = slugify(MARK + title)
        taken = Work.query.filter_by(slug=slug).first()
        db.session.add(Work(title=MARK + title, client_name="Sample client", category=cat, duration=length,
                            sort_order=start + i, slug=None if taken else slug, year="2026",
                            has_case_study=i < 6 and not taken, preview_key=key(f"{scene}.mp4"),
                            video_key=key(f"{scene}.mp4"), poster_key=key(f"{scene}.jpg"), **CASE))
    start = first(Client, len(CLIENTS))
    for i, (name, logo) in enumerate(CLIENTS):
        db.session.add(Client(name=MARK + name, logo_key=key(logo and f"{logo}.png"), sort_order=start + i))
    start = first(Review, len(REVIEWS))
    for i, (quote, author, face) in enumerate(REVIEWS):
        db.session.add(Review(quote=quote, author=MARK + author, role="Sample review", avatar_key=key(f"{face}.jpg"),
                              sort_order=start + i))
    db.session.commit()
    return True


def remove_samples():
    """Take the sample items out of the draft. Returns (items removed, files still needed by the live site)."""
    n = 0
    for model, col in _items():
        for row in model.query.filter(col.startswith(MARK, autoescape=True)).all():
            db.session.delete(row)
            n += 1
    db.session.flush()
    # Keep files the live version still shows, and files somebody reused for their own work.
    live = set()
    if published_version() is not None:
        snap = live_snapshot()
        live = {v for part in ("works", "clients", "reviews") for item in snap.get(part, [])
                for k, v in item.items() if k.endswith("_key") and v}
    used, waiting = usage_map(), 0
    for mf in _files():
        if mf.key in live:
            waiting += 1
        elif mf.key not in used:
            delete_media(mf)
    db.session.commit()
    return n, waiting
