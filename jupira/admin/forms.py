from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, IntegerField, PasswordField, SelectField, StringField, TextAreaField
from wtforms.validators import URL, DataRequired, EqualTo, Length, NumberRange, Optional, Regexp, ValidationError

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


class FirstAdminForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=64)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=MIN_PASSWORD_LENGTH, max=256)],
                             description=f"At least {MIN_PASSWORD_LENGTH} characters.")
    repeat = PasswordField("Repeat password", validators=[DataRequired(), EqualTo("password", "Passwords do not match.")])
    code = StringField("Authenticator code", validators=[DataRequired(), Regexp(r"^\s*\d{3}\s?\d{3}\s*$", message="6 digits")])


class WorkForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=120)])
    client_name = StringField("Client", validators=[Optional(), Length(max=120)])
    category = SelectField("Category", choices=list(CATEGORIES))
    duration = StringField("Length shown on the tile", validators=[Optional(), Length(max=16)], description="e.g. 1:30")
    preview_url = StringField("…or paste a link", validators=[Optional(), Length(max=500), _media_url])
    video_url = StringField("…or paste a link", validators=[Optional(), Length(max=500), _media_url])
    poster_url = StringField("…or paste a link", validators=[Optional(), Length(max=500), _media_url])
    sort_order = IntegerField("Order", default=0, validators=[Optional(), NumberRange(min=-10000, max=10000)],
                              description="Lower numbers come first.")
    is_published = BooleanField("Show on the site", default=True)
    year = StringField("Year", validators=[Optional(), Length(max=10)])
    tags = StringField("Tags", validators=[Optional(), Length(max=300)], description="Comma separated, e.g. Music video, VFX")
    has_case_study = BooleanField("Give it its own case-study page", default=False)
    slug = StringField("Page address", validators=[Optional(), Length(max=140), Regexp(r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
                       message="Lowercase letters, numbers and dashes only")],
                       description="The end of /work/… . Leave empty to make one from the title.")
    summary = TextAreaField("Short summary", validators=[Optional(), Length(max=600)],
                            description="One or two lines under the title. Also used for search engines and share cards.")
    challenge = TextAreaField("The brief", validators=[Optional(), Length(max=4000)])
    approach = TextAreaField("What we did", validators=[Optional(), Length(max=4000)])
    result = TextAreaField("The result", validators=[Optional(), Length(max=4000)])
    credits = TextAreaField("Credits", validators=[Optional(), Length(max=2000)], description="One per line, e.g. Director: Asha Rao")


class ClientForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=120)])
    logo_url = StringField("…or paste a link", validators=[Optional(), Length(max=500), _media_url])
    website_url = StringField("Website", validators=[Optional(), Length(max=500), URL(require_tld=True)])
    sort_order = IntegerField("Order", default=0, validators=[Optional(), NumberRange(min=-10000, max=10000)])
    is_visible = BooleanField("Show on the site", default=True)


class ReviewForm(FlaskForm):
    quote = TextAreaField("Review", validators=[DataRequired(), Length(max=1000)])
    author = StringField("Name", validators=[DataRequired(), Length(max=120)])
    role = StringField("Role / channel", validators=[Optional(), Length(max=120)])
    avatar_url = StringField("…or paste a link", validators=[Optional(), Length(max=500), _media_url])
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
    follow_up_on = DateField("Follow up on", validators=[Optional()])


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField("New password", validators=[DataRequired(), Length(min=MIN_PASSWORD_LENGTH, max=256)])
    code = StringField("Authenticator code", validators=[DataRequired(), Regexp(r"^\s*\d{3}\s?\d{3}\s*$", message="6 digits")])


class MediaUploadForm(FlaskForm):
    title = StringField("Name (optional)", validators=[Optional(), Length(max=200)])


class MediaEditForm(FlaskForm):
    title = StringField("Name", validators=[Optional(), Length(max=200)])


class ConfirmForm(FlaskForm):
    """Empty form: only carries the CSRF token for delete / sign-out buttons."""
