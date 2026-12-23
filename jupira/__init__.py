"""Jupira Studio portfolio: Flask app factory."""
import logging
import os

from flask import Flask, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .extensions import csrf, db, limiter, login_manager, migrate
from .security import apply_security_headers
from .storage import get_storage, image_srcset, image_url, media_url
from .text import initials, rich

log = logging.getLogger(__name__)


def _asset_url(app):
    """url_for('static') plus a version stamp, so browsers can cache files for a year safely."""
    import os

    from flask import url_for
    stamps = {}

    def asset(filename):
        if filename not in stamps or app.debug:
            try:
                stamps[filename] = int(os.path.getmtime(os.path.join(app.static_folder, filename)))
            except OSError:
                stamps[filename] = 0
        return url_for("static", filename=filename, v=stamps[filename])

    return asset


def create_app(config_object=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object or Config)

    if app.config["SECRET_KEY"] == "dev-only-change-me":
        # A known key lets anyone forge an admin session. Allow it only for a local SQLite try-out.
        looks_live = (app.config.get("ENV_NAME") == "production" or os.environ.get("PORT")
                      or not app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"))
        if looks_live and not app.config.get("TESTING"):
            raise RuntimeError("Set SECRET_KEY (a long random string) before running on a server.")
        log.warning("SECRET_KEY is not set: fine on your own computer, never on a server.")

    proxies = app.config.get("TRUSTED_PROXIES", 0)
    if proxies:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies, x_host=proxies)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.init_app(app)

    from .models import AdminUser

    login_manager.session_protection = "strong"
    login_manager.login_message = None

    @login_manager.user_loader
    def load_user(user_id):
        try:
            uid, version = (int(x) for x in user_id.split(":", 1))
        except ValueError:
            return None
        user = db.session.get(AdminUser, uid)
        if user is None or user.session_version != version or not user.is_active:
            return None
        return user

    @login_manager.request_loader
    def load_remembered(_request):
        # Runs when there is no signed-in session: is this a remembered device?
        from .accounts import admin_from_device
        return admin_from_device()

    @login_manager.unauthorized_handler
    def unauthorized():
        # Behave like the page does not exist; the login page is the only door.
        return render_template("errors/404.html"), 404

    from .public import bp as public_bp

    app.register_blueprint(public_bp)

    prefix = app.config.get("ADMIN_URL_PREFIX")
    if prefix:
        from .admin import bp as admin_bp

        app.register_blueprint(admin_bp, url_prefix=prefix)
    else:
        log.warning("ADMIN_URL_PREFIX is not set (or unsafe): the admin dashboard is turned off.")

    app.jinja_env.filters["rich"] = rich
    app.jinja_env.filters["initials"] = initials
    app.jinja_env.globals["media_url"] = media_url
    app.jinja_env.globals["image_url"] = image_url
    app.jinja_env.globals["image_srcset"] = image_srcset
    app.jinja_env.globals["asset"] = _asset_url(app)

    from .analytics import record_page_view

    @app.after_request
    def headers(response):
        is_admin = bool(prefix) and request.path.startswith(prefix)
        if not is_admin:
            response = record_page_view(response)
        origin = None
        if is_admin and request.endpoint in ("admin.files", "admin.file_view", "admin.item_new", "admin.item_edit"):
            try:
                origin = get_storage().upload_origin()
            except Exception:  # noqa: BLE001 - storage is not set up: uploads go through this app
                log.exception("No direct uploads")
        return apply_security_headers(response, is_admin=is_admin, upload_origin=origin)

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(429)
    def too_many(_e):
        return render_template("errors/429.html"), 429

    from .cli import register_cli

    register_cli(app)
    return app
