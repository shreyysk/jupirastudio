"""Database models.

Kept portable: only types that work the same on SQLite and Postgres, so the
database can be swapped by changing DATABASE_URL and running `flask db upgrade`.
"""
from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import func

from .extensions import db

# The dock on the homepage has one button per category, so the list is fixed in code.
CATEGORIES = ["Songs", "Micro Dramas", "Ads", "3D", "AI Films", "Others"]


def utcnow():
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now())


class AdminUser(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "admin_users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    totp_secret = db.Column(db.String(64), nullable=False)
    is_active_flag = db.Column("is_active", db.Boolean, nullable=False, default=True)
    # Bumped on password change / logout-everywhere; part of the session id so old sessions die.
    session_version = db.Column(db.Integer, nullable=False, default=1)
    # Last TOTP time-step used, so one code cannot be replayed.
    last_totp_step = db.Column(db.BigInteger, nullable=True)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    @property
    def is_active(self):
        return bool(self.is_active_flag)

    def get_id(self):
        return f"{self.id}:{self.session_version}"


class Work(TimestampMixin, db.Model):
    """A video in the moving grid on the homepage."""

    __tablename__ = "works"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    client_name = db.Column(db.String(120), nullable=False, default="")
    category = db.Column(db.String(32), nullable=False, index=True)
    duration = db.Column(db.String(16), nullable=False, default="")  # shown as text, e.g. "1:30"
    # Media: either an uploaded file (*_key, its path in storage) or a pasted link (*_url).
    preview_url = db.Column(db.String(500), nullable=True)  # short silent loop in the grid
    video_url = db.Column(db.String(500), nullable=True)  # full video when a tile plays
    poster_url = db.Column(db.String(500), nullable=True)
    preview_key = db.Column(db.String(300), nullable=True)
    video_key = db.Column(db.String(300), nullable=True)
    poster_key = db.Column(db.String(300), nullable=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0, index=True)
    is_published = db.Column(db.Boolean, nullable=False, default=True)
    # Case-study page at /work/<slug>
    slug = db.Column(db.String(140), nullable=True)
    __table_args__ = (db.UniqueConstraint("slug", name="uq_works_slug"),)
    has_case_study = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    year = db.Column(db.String(10), nullable=True)
    summary = db.Column(db.Text, nullable=True)
    challenge = db.Column(db.Text, nullable=True)
    approach = db.Column(db.Text, nullable=True)
    result = db.Column(db.Text, nullable=True)
    credits = db.Column(db.Text, nullable=True)  # one "Role: Name" per line
    tags = db.Column(db.String(300), nullable=True)  # comma separated


class Client(TimestampMixin, db.Model):
    """A name in the 'People we've worked with' strip."""

    __tablename__ = "clients"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    logo_url = db.Column(db.String(500), nullable=True)
    logo_key = db.Column(db.String(300), nullable=True)
    website_url = db.Column(db.String(500), nullable=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0, index=True)
    is_visible = db.Column(db.Boolean, nullable=False, default=True)


class Review(TimestampMixin, db.Model):
    __tablename__ = "reviews"

    id = db.Column(db.Integer, primary_key=True)
    quote = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(120), nullable=False, default="")
    avatar_url = db.Column(db.String(500), nullable=True)
    avatar_key = db.Column(db.String(300), nullable=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0, index=True)
    is_visible = db.Column(db.Boolean, nullable=False, default=True)


PROCESS_ICONS = ["idea", "board", "draft", "fix", "final"]


class ProcessStep(TimestampMixin, db.Model):
    __tablename__ = "process_steps"

    id = db.Column(db.Integer, primary_key=True)
    icon = db.Column(db.String(32), nullable=False, default="idea")
    title = db.Column(db.String(80), nullable=False)
    body = db.Column(db.Text, nullable=False, default="")
    more = db.Column(db.Text, nullable=False, default="")  # shown on hover
    sort_order = db.Column(db.Integer, nullable=False, default=0, index=True)


class SiteSetting(TimestampMixin, db.Model):
    """Editable page text (and, later, theme/UI options) as key/value rows.

    `setting_group` lets future rounds add e.g. a "theme" group without a schema change.
    """

    __tablename__ = "site_settings"

    key = db.Column(db.String(64), primary_key=True)
    setting_group = db.Column(db.String(32), nullable=False, default="text", index=True)
    value = db.Column(db.Text, nullable=False, default="")


class BookingRequest(TimestampMixin, db.Model):
    """A request sent from the 'Book your project' form."""

    __tablename__ = "booking_requests"

    STATUSES = ["new", "contacted", "meeting set", "won", "closed"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), nullable=True)
    whatsapp = db.Column(db.String(40), nullable=True)
    contact_via = db.Column(db.String(20), nullable=False, default="WhatsApp")
    video_type = db.Column(db.String(40), nullable=False)
    length = db.Column(db.String(40), nullable=True)
    deadline = db.Column(db.Date, nullable=True)
    plan = db.Column(db.Text, nullable=False)
    reference_links = db.Column(db.Text, nullable=True)  # one link per line
    attachment_names = db.Column(db.Text, nullable=True)  # file names only until R2 uploads exist
    currency = db.Column(db.String(3), nullable=False, default="INR")
    budget = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="new", index=True)
    notes = db.Column(db.Text, nullable=True)  # internal notes, admin only
    ip_address = db.Column(db.String(64), nullable=True)
    read_at = db.Column(db.DateTime(timezone=True), nullable=True)  # first opened by an admin
    follow_up_on = db.Column(db.Date, nullable=True, index=True)
    source = db.Column(db.String(200), nullable=True)  # where the visitor came from (referrer / utm)
    landing = db.Column(db.String(300), nullable=True)  # first page they saw

    attachments = db.relationship("BookingAttachment", backref="request", cascade="all, delete-orphan",
                                  order_by="BookingAttachment.id")


class BookingAttachment(db.Model):
    """A file a visitor sent with the booking form. Private: only admins can download it."""

    __tablename__ = "booking_attachments"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("booking_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    key = db.Column(db.String(300), nullable=False, unique=True)
    original_name = db.Column(db.String(255), nullable=False)
    content_type = db.Column(db.String(120), nullable=False)
    size_bytes = db.Column(db.BigInteger, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())


class PageView(db.Model):
    """One page view. No cookies and no IP addresses are stored; `visitor` is a hash that changes every day."""

    __tablename__ = "page_views"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    day = db.Column(db.Date, nullable=False, index=True)
    path = db.Column(db.String(300), nullable=False)
    referrer = db.Column(db.String(200), nullable=True)  # host only, e.g. instagram.com
    utm_source = db.Column(db.String(100), nullable=True)
    device = db.Column(db.String(10), nullable=True)  # mobile | tablet | desktop
    visitor = db.Column(db.String(32), nullable=False, index=True)


class SiteEvent(db.Model):
    """Things visitors do: play a video, open a case study, send the booking form."""

    __tablename__ = "site_events"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    day = db.Column(db.Date, nullable=False, index=True)
    kind = db.Column(db.String(30), nullable=False, index=True)
    label = db.Column(db.String(200), nullable=True)
    visitor = db.Column(db.String(32), nullable=True)


class MediaFile(TimestampMixin, db.Model):
    """A file an admin uploaded (video, image or document)."""

    __tablename__ = "media_files"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(300), unique=True, nullable=False)  # path inside the storage backend
    backend = db.Column(db.String(16), nullable=False, default="local")
    original_name = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(16), nullable=False, index=True)  # video | image | document
    content_type = db.Column(db.String(120), nullable=False)
    size_bytes = db.Column(db.BigInteger, nullable=True)
    title = db.Column(db.String(200), nullable=True)  # optional friendly name

    @property
    def label(self):
        return self.title or self.original_name


# Which columns of which models point at uploaded files: (model, slot) -> column "<slot>_key".
MEDIA_SLOTS = {
    "works": [("preview", "video", "Preview loop (silent, shown in the moving grid)"),
              ("video", "video", "Full video (plays when the tile is selected)"),
              ("poster", "image", "Poster image (shown while the preview loads)")],
    "clients": [("logo", "image", "Logo (round avatar; initials are shown without it)")],
    "reviews": [("avatar", "image", "Photo")],
}


class SiteVersion(db.Model):
    """A frozen copy of all site content. The one with is_published=True is what visitors see."""

    __tablename__ = "site_versions"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    created_by = db.Column(db.String(64), nullable=True)
    note = db.Column(db.String(200), nullable=True)
    data = db.Column(db.Text, nullable=False)  # JSON
    data_hash = db.Column(db.String(64), nullable=False)
    is_published = db.Column(db.Boolean, nullable=False, default=False, index=True)
