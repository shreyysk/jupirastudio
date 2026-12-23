"""Command line tools: `flask create-admin`, `flask seed`, `flask set-password`, ..."""
import getpass
import sys

import click
from email_validator import EmailNotValidError, validate_email
from flask import current_app

from .accounts import adopt_admin_email, email_taken, end_all_sessions, normalize
from .accounts import set_password as change_password
from .content import seed_starter_content
from .extensions import db
from .models import AdminUser
from .security import MIN_PASSWORD_LENGTH, hash_password


def _ask_password():
    while True:
        pw = getpass.getpass("Password: ")
        if len(pw) < MIN_PASSWORD_LENGTH:
            click.echo(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
            continue
        if getpass.getpass("Repeat password: ") != pw:
            click.echo("Passwords do not match.")
            continue
        return pw


def _clean_email(email, user=None):
    try:
        email = normalize(validate_email(email, check_deliverability=False).normalized)
    except EmailNotValidError as e:
        raise click.ClickException(str(e))
    if email_taken(email, user):
        raise click.ClickException("Another admin already uses that email.")
    return email


def _admin_login_url():
    prefix = current_app.config.get("ADMIN_URL_PREFIX")
    if not prefix:
        return "(set ADMIN_URL_PREFIX in .env first; the admin is off without it)"
    return f"{prefix}/login"


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--username", prompt=True, help="Login name for the admin.")
    @click.option("--email", default=None, help="For signing in and password resets.")
    @click.option("--password-stdin", is_flag=True, help="Read the password from standard input (for scripts).")
    def create_admin(username, email, password_stdin):
        """Create an admin user with a password."""
        username = username.strip().lower()
        if not username:
            raise click.UsageError("Username cannot be empty.")
        if AdminUser.query.filter_by(username=username).first():
            raise click.ClickException(f"An admin called {username!r} already exists.")
        if email is None and not password_stdin:
            email = click.prompt("Email (for password resets; Enter to skip)", default="", show_default=False)
        email = _clean_email(email) if email else None
        if password_stdin:
            password = sys.stdin.readline().rstrip("\n")
            if len(password) < MIN_PASSWORD_LENGTH:
                raise click.ClickException(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        else:
            password = _ask_password()
        user = AdminUser(username=username, email=email, password_hash=hash_password(password))
        db.session.add(user)
        db.session.commit()
        click.echo(f"\nAdmin {username!r} created.")
        click.echo(f"Sign in at: {_admin_login_url()}")

    @app.cli.command("set-password")
    @click.argument("username")
    def set_password(username):
        """Change an admin's password (also signs them out everywhere)."""
        user = AdminUser.query.filter_by(username=username.strip().lower()).first()
        if not user:
            raise click.ClickException("No such admin.")
        change_password(user, _ask_password())
        click.echo("Password changed.")

    @app.cli.command("set-email")
    @click.argument("username")
    @click.argument("email")
    def set_email(username, email):
        """Set the email an admin signs in with and gets password reset codes at."""
        user = AdminUser.query.filter_by(username=username.strip().lower()).first()
        if not user:
            raise click.ClickException("No such admin.")
        user.email = _clean_email(email, user)
        db.session.commit()
        click.echo(f"{user.username} now uses {user.email}.")

    @app.cli.command("set-active")
    @click.argument("username")
    @click.argument("active", type=bool)
    def set_active(username, active):
        """Turn an admin account on or off: `flask set-active name false`."""
        user = AdminUser.query.filter_by(username=username.strip().lower()).first()
        if not user:
            raise click.ClickException("No such admin.")
        user.is_active_flag = active
        end_all_sessions(user)
        click.echo(f"{user.username} is now {'active' if active else 'turned off'}.")

    @app.cli.command("seed")
    @click.option("--first-run", is_flag=True, help="Only if the site was never published (safe on every start).")
    def seed(first_run):
        """Fill empty tables with the sample content from the design."""
        if first_run:
            # Runs on every start of the live server, which has no command line of its own.
            if adopt_admin_email():
                click.echo("Gave the admin the ADMIN_EMAIL address.")
            from .site import published_version
            if published_version() is not None:
                click.echo("Already published before; sample content not added.")
                return
        added = seed_starter_content()
        if added:
            from .site import publish, published_version
            if published_version() is None:
                publish("Starter content")
        click.echo("Added: " + ", ".join(added) if added else "Nothing to add; content already exists.")

    @app.cli.command("sample-content")
    @click.option("--remove", is_flag=True, help="Take the sample content out again.")
    def sample_content(remove):
        """Add labelled sample works, clients and reviews to the draft (or remove them)."""
        from .sample import load_samples, remove_samples
        if remove:
            n, waiting = remove_samples()
            click.echo(f"Removed {n} items." + (" Publish, then run this again to remove their files." if waiting else ""))
        else:
            click.echo("Sample content added to the draft." if load_samples() else "Already there.")

    @app.cli.command("publish")
    @click.option("--note", default="Published from the command line")
    def publish_cmd(note):
        """Publish the current draft."""
        from .site import publish
        v = publish(note)
        click.echo(f"Version {v.id} is live.")

    @app.cli.command("make-image-sizes")
    def make_image_sizes():
        """(Re)make the small WebP copies of every uploaded image."""
        from .models import MediaFile
        from .storage import make_variants
        n = 0
        for mf in MediaFile.query.filter_by(kind="image").all():
            n += 1 if make_variants(mf.key) else 0
        click.echo(f"Made small copies for {n} images.")

    @app.cli.command("admin-url")
    def admin_url():
        """Print where the admin login lives."""
        click.echo(_admin_login_url())

    @app.cli.command("prune-stats")
    @click.option("--keep-days", type=int, default=None, help="Defaults to ANALYTICS_KEEP_DAYS (400).")
    def prune_stats(keep_days):
        """Delete visitor stats older than the keep period (run it daily or weekly from cron)."""
        from .analytics import prune
        click.echo(f"Removed {prune(keep_days)} old stat rows.")

    @app.cli.command("test-email")
    @click.argument("to", required=False)
    def test_email(to):
        """Send a test email (to the alert list, or to TO)."""
        from .content import load_settings
        from .mailer import alert_recipients, mail_configured, send_mail
        if not mail_configured():
            raise click.ClickException("MAIL_FROM and MAIL_SERVER (or RESEND_API_KEY) are not set.")
        people = [to] if to else alert_recipients(load_settings())
        send_mail(people, "Test email from your Jupira Studio website", "It works.", wait=True)
        click.echo("Sent to " + ", ".join(people))

    @app.cli.command("export-static")
    @click.option("--out", default="site", show_default=True, help="Folder to write. It is replaced each time.")
    @click.option("--api", default=None, help="The Flask server's public address (defaults to PUBLIC_API_URL).")
    def export_static(out, api):
        """Write the published site as static files for Netlify (see README: Hosting on Netlify)."""
        from .static_export import ExportError, export_to_folder
        if api is not None:
            app.config["PUBLIC_API_URL"] = api.rstrip("/")
        if not app.config.get("PUBLIC_API_URL"):
            click.echo("Warning: PUBLIC_API_URL is not set, so the booking form on the static site will not work.", err=True)
        try:
            s = export_to_folder(out)
        except ExportError as e:
            raise click.ClickException(str(e))
        click.echo(f"Wrote {s['pages']} pages and {s['media']} media files to {out}/. Bookings go to {s['api'] or '(nowhere)'}.")

    @app.cli.command("check-config")
    def check_config():
        """List what is set up and what is still missing before going live."""
        from .mailer import mail_configured
        from .site import published_version
        from .storage import get_storage
        c = app.config
        rows = []

        def row(ok, name, hint):
            rows.append(("OK  " if ok else "TODO", name, hint))

        row(c["SECRET_KEY"] not in ("", "dev-only-change-me"), "SECRET_KEY", "long random string")
        row(bool(c.get("ADMIN_URL_PREFIX")), "ADMIN_URL_PREFIX", "hidden admin address")
        db_url = c["SQLALCHEMY_DATABASE_URI"]
        row(True, "Database", "Postgres" if db_url.startswith("postgresql") else "SQLite file (fine for one server with a disk)")
        row(AdminUser.query.count() > 0, "Admin account", "flask create-admin")
        row(published_version() is not None, "Published site", "press Publish in the admin, or flask publish")
        try:
            store = get_storage()
            row(True, "File storage", store.name + (f" bucket {c['S3_BUCKET']}" if store.name == "s3" else f" folder {c['UPLOAD_FOLDER']}"))
        except Exception as e:  # noqa: BLE001
            row(False, "File storage", str(e))
        row(mail_configured(), "Email alerts", "MAIL_FROM and RESEND_API_KEY, or MAIL_SERVER, MAIL_USERNAME, MAIL_PASSWORD")
        row(bool(c.get("SITE_URL")), "SITE_URL", "the public site address, e.g. https://jupirastudio.com")
        row(bool(c.get("PUBLIC_API_URL")), "PUBLIC_API_URL", "this server's address, needed for the Netlify copy")
        if c.get("PUBLIC_API_URL"):
            row(bool(c["GITHUB_PUBLISH_KEY"]), "GITHUB_PUBLISH_KEY", "lets Publish update the public site at once")
        row(c.get("ENV_NAME") == "production", "APP_ENV=production", "on the live server only")
        for status, name, hint in rows:
            click.echo(f"[{status}] {name:<18} {hint}")
