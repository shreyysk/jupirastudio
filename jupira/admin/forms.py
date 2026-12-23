from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, EmailField, IntegerField, PasswordField, SelectField, StringField, TextAreaField
from wtforms.validators import URL, DataRequired, Email, EqualTo, Length, NumberRange, Optional, Regexp, ValidationError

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


def _code_field():
    return StringField("6-digit code", validators=[DataRequired(), Regexp(r"^\s*\d{3}\s?\d{3}\s*$", message="Type the 6 digits.")],
                       render_kw={"inputmode": "numeric", "autocomplete": "one-time-code", "maxlength": 7, "placeholder": "123 456"})


def _new_password_field(label="New password"):
    return PasswordField(label, validators=[DataRequired(), Length(min=MIN_PASSWORD_LENGTH, max=256)],
                         description=f"At least {MIN_PASSWORD_LENGTH} characters.", render_kw={"autocomplete": "new-password"})


def _current_password_field():
    return PasswordField("Current password", validators=[DataRequired(), Length(max=256)],
                         render_kw={"autocomplete": "current-password"})


def _username_field(label="Username or email"):
    return StringField(label, validators=[DataRequired(), Length(max=254)],
                       render_kw={"autocomplete": "username", "autocapitalize": "none", "spellcheck": "false"})


class LoginForm(FlaskForm):
    username = _username_field()
    password = PasswordField("Password", validators=[DataRequired(), Length(max=256)],
                             render_kw={"autocomplete": "current-password"})
    remember = BooleanField("Remember this device")


class ForgotForm(FlaskForm):
    username = _username_field()


class ResetForm(FlaskForm):
    code = _code_field()
    password = _new_password_field()
    repeat = PasswordField("Repeat new password", validators=[DataRequired(), EqualTo("password", "Passwords do not match.")],
                           render_kw={"autocomplete": "new-password"})


class FirstAdminForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=64)],
                           render_kw={"autocomplete": "username", "autocapitalize": "none", "spellcheck": "false"})
    email = EmailField("Email", validators=[DataRequired(), Length(max=254), Email("That does not look like an email address.")],
                       description="For signing in and resetting your password.", render_kw={"autocomplete": "email"})
    password = _new_password_field("Password")
    repeat = PasswordField("Repeat password", validators=[DataRequired(), EqualTo("password", "Passwords do not match.")],
                           render_kw={"autocomplete": "new-password"})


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
    current_password = _current_password_field()
    new_password = _new_password_field()


class EmailChangeForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Length(max=254), Email("That does not look like an email address.")],
                       render_kw={"autocomplete": "email"})
    email_password = _current_password_field()


class CodeForm(FlaskForm):
    code = _code_field()


class MediaUploadForm(FlaskForm):
    title = StringField("Name (optional)", validators=[Optional(), Length(max=200)])


class MediaEditForm(FlaskForm):
    title = StringField("Name", validators=[Optional(), Length(max=200)])


class ConfirmForm(FlaskForm):
    """Empty form: only carries the CSRF token for delete / sign-out buttons."""
