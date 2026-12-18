from flask_wtf import FlaskForm
from wtforms import BooleanField, IntegerField, PasswordField, SelectField, StringField, TextAreaField
from wtforms.validators import URL, DataRequired, Length, NumberRange, Optional, Regexp, ValidationError

from ..models import CATEGORIES, PROCESS_ICONS, BookingRequest
from ..security import MIN_PASSWORD_LENGTH


def _media_url(form, field):
    """Allow empty, an https link, or a site-relative /static/... path."""
    v = (field.data or "").strip()
    field.data = v or None
    if not v:
        return
    if v.startswith("/") and not v.startswith("//"):
        return
    if not v.lower().startswith("https://"):
        raise ValidationError("Use an https:// link (or a /static/... path).")


class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=64)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=256)])
    code = StringField("Authenticator code", validators=[DataRequired(), Regexp(r"^\s*\d{3}\s?\d{3}\s*$", message="6 digits")])


class WorkForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=120)])
    client_name = StringField("Client", validators=[Optional(), Length(max=120)])
    category = SelectField("Category", choices=list(CATEGORIES))
    duration = StringField("Length shown on the tile", validators=[Optional(), Length(max=16)], description="e.g. 1:30")
    preview_url = StringField("Preview loop link (.mp4, silent)", validators=[Optional(), Length(max=500), _media_url],
                              description="Short silent loop shown in the moving grid. Optional.")
    video_url = StringField("Full video link (.mp4)", validators=[Optional(), Length(max=500), _media_url],
                            description="Plays when the tile is selected. Optional.")
    poster_url = StringField("Poster image link", validators=[Optional(), Length(max=500), _media_url])
    sort_order = IntegerField("Order", default=0, validators=[Optional(), NumberRange(min=-10000, max=10000)],
                              description="Lower numbers come first.")
    is_published = BooleanField("Show on the site", default=True)


class ClientForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=120)])
    logo_url = StringField("Logo image link", validators=[Optional(), Length(max=500), _media_url],
                           description="Round avatar. Without it, initials are shown.")
    website_url = StringField("Website", validators=[Optional(), Length(max=500), URL(require_tld=True)])
    sort_order = IntegerField("Order", default=0, validators=[Optional(), NumberRange(min=-10000, max=10000)])
    is_visible = BooleanField("Show on the site", default=True)


class ReviewForm(FlaskForm):
    quote = TextAreaField("Review", validators=[DataRequired(), Length(max=1000)])
    author = StringField("Name", validators=[DataRequired(), Length(max=120)])
    role = StringField("Role / channel", validators=[Optional(), Length(max=120)])
    avatar_url = StringField("Photo link", validators=[Optional(), Length(max=500), _media_url])
    sort_order = IntegerField("Order", default=0, validators=[Optional(), NumberRange(min=-10000, max=10000)])
    is_visible = BooleanField("Show on the site", default=True)


class ProcessStepForm(FlaskForm):
    icon = SelectField("Icon", choices=list(PROCESS_ICONS))
    title = StringField("Title", validators=[DataRequired(), Length(max=80)])
    body = TextAreaField("Text", validators=[Optional(), Length(max=400)])
    more = TextAreaField("Extra text (shown on hover)", validators=[Optional(), Length(max=300)])
    sort_order = IntegerField("Order", default=0, validators=[Optional(), NumberRange(min=-10000, max=10000)])


class RequestForm(FlaskForm):
    status = SelectField("Status", choices=list(BookingRequest.STATUSES))
    notes = TextAreaField("Internal notes", validators=[Optional(), Length(max=5000)])


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField("New password", validators=[DataRequired(), Length(min=MIN_PASSWORD_LENGTH, max=256)])
    code = StringField("Authenticator code", validators=[DataRequired(), Regexp(r"^\s*\d{3}\s?\d{3}\s*$", message="6 digits")])


class ConfirmForm(FlaskForm):
    """Empty form: only carries the CSRF token for delete / sign-out buttons."""
