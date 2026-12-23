"""Signing in and out, password reset, the first admin, and the account page."""
from flask import abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user

from .. import accounts
from ..extensions import db, limiter
from ..mailer import mail_configured
from ..models import AdminDevice, AdminUser
from ..security import hash_password, verify_password
from . import bp
from .forms import (CodeForm, ConfirmForm, EmailChangeForm, FirstAdminForm, ForgotForm, LoginForm, PasswordChangeForm,
                    ResetForm)
from .routes import admin_required

# Every form here that takes a password or a code gets the sign-in limit, counted per form and address.
limited = limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"], methods=["POST"])


def _sign_out(message=None):
    """End this browser's session and send it to the sign-in page."""
    logout_user()
    session.clear()
    if message:
        flash(message, "ok")
    response = redirect(url_for("admin.login"))
    accounts.clear_device_cookie(response)
    return response


@bp.route("/login", methods=["GET", "POST"])
@limited
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        user = accounts.check_sign_in(form.username.data, form.password.data)
        if user:
            session.clear()  # drops anything set before sign-in
            session.permanent = True
            response = redirect(url_for("admin.dashboard"))
            if form.remember.data:
                accounts.remember_device(user, response)  # this cookie signs them in; see admin_from_device
            else:
                login_user(user, remember=False)
            current_app.logger.info("Admin sign-in: %s from %s", user.username, request.remote_addr)
            return response
        current_app.logger.warning("Failed admin sign-in from %s", request.remote_addr)
        # Same message whatever was wrong, so it does not reveal which part failed.
        flash("Those details did not work. After several wrong tries, sign-in pauses for "
              f"{current_app.config['LOGIN_LOCK_MINUTES']} minutes.", "error")
    return render_template("admin/login.html", form=form)


@bp.route("/forgot", methods=["GET", "POST"])
@limited
def forgot():
    form = ForgotForm()
    can_mail = mail_configured()
    if can_mail and form.validate_on_submit():
        session["reset_token"] = accounts.request_reset(form.username.data)
        return redirect(url_for("admin.reset"))
    return render_template("admin/forgot.html", form=form, can_mail=can_mail)


@bp.route("/reset", methods=["GET", "POST"])
@limited
def reset():
    if not session.get("reset_token"):
        return redirect(url_for("admin.forgot"))
    form = ResetForm()
    if form.validate_on_submit():
        user = accounts.finish_reset(session["reset_token"], form.code.data, form.password.data)
        if user:
            current_app.logger.info("Password reset by email code: %s from %s", user.username, request.remote_addr)
            return _sign_out("Your password is changed. Sign in with the new one.")
        current_app.logger.warning("Wrong password reset code from %s", request.remote_addr)
        form.code.errors = ["That code did not work or has expired. Check it, or ask for a new one."]
    return render_template("admin/reset.html", form=form)


@bp.route("/setup", methods=["GET", "POST"])
@limited
def first_admin():
    """Make the first admin in the browser, for hosts without a command line.

    Needs ADMIN_SETUP=on and closes for good as soon as one admin exists.
    """
    if not current_app.config.get("ADMIN_SETUP") or AdminUser.query.count():
        abort(404)
    form = FirstAdminForm()
    if form.validate_on_submit():
        user = AdminUser(username=accounts.normalize(form.username.data), email=accounts.normalize(form.email.data),
                         password_hash=hash_password(form.password.data))
        db.session.add(user)
        db.session.commit()
        session.clear()
        current_app.logger.info("First admin created: %s", user.username)
        flash("Your admin is ready. Sign in with your username or email.", "ok")
        return redirect(url_for("admin.login"))
    return render_template("admin/setup.html", form=form)


@bp.post("/logout")
@admin_required
def logout():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    accounts.forget_this_device()
    return _sign_out()


# ---------- account ----------

def _account_page(password_form=None, email_form=None):
    from flask import g
    # formdata=None: a form that was not the one sent stays empty instead of showing the other one's errors.
    return render_template("admin/account.html", form=password_form or PasswordChangeForm(formdata=None),
                           email_form=email_form or EmailChangeForm(formdata=None), code_form=CodeForm(formdata=None),
                           pending_email=session.get("email_pending"), devices=accounts.devices_of(current_user),
                           this_device=g.get("admin_device_id"))


@bp.get("/account")
@admin_required
def account():
    return _account_page()


@bp.post("/account/password")
@limited
@admin_required
def change_password():
    form = PasswordChangeForm()
    if form.validate_on_submit():
        user = current_user._get_current_object()
        if verify_password(user.password_hash, form.current_password.data):
            accounts.set_password(user, form.new_password.data)
            accounts.notify_password_changed(user)
            return _sign_out("Password changed. Please sign in again.")
        form.current_password.errors = ["That is not your current password."]
    return _account_page(password_form=form)


@bp.post("/account/email")
@limited
@admin_required
def change_email():
    form = EmailChangeForm()
    if form.validate_on_submit():
        user = current_user._get_current_object()
        email = accounts.normalize(form.email.data)
        if not verify_password(user.password_hash, form.email_password.data):
            form.email_password.errors = ["That is not your current password."]
        elif accounts.email_taken(email, user):
            form.email.errors = ["Another admin already uses that address."]
        elif not mail_configured():
            # No way to send a code (a copy on your own computer): save it as typed.
            user.email = email
            db.session.commit()
            flash("Email saved.", "ok")
            return redirect(url_for("admin.account"))
        else:
            try:
                token = accounts.request_email_change(user, email)
            except Exception as e:  # noqa: BLE001 - show the admin what the mail service said
                current_app.logger.exception("Could not send an email confirmation code")
                form.email.errors = [f"Could not send a code there: {e}"]
            else:
                if token:
                    session["email_token"], session["email_pending"] = token, email
                    return redirect(url_for("admin.account") + "#your-email")
                form.email.errors = ["Too many codes asked for. Try again in an hour."]
    return _account_page(email_form=form)


@bp.post("/account/email/confirm")
@limited
@admin_required
def confirm_email():
    form = CodeForm()
    if not session.get("email_token"):
        return redirect(url_for("admin.account"))
    if request.form.get("cancel"):
        session.pop("email_token", None), session.pop("email_pending", None)
        return redirect(url_for("admin.account"))
    email = None
    if form.validate_on_submit():
        email = accounts.finish_email_change(current_user._get_current_object(), session["email_token"], form.code.data)
    if email:
        session.pop("email_token", None), session.pop("email_pending", None)
        flash(f"{email} is confirmed. You can sign in with it and use it to reset your password.", "ok")
    else:
        flash("That code did not work or has expired. Check it, or cancel and ask for a new one.", "error")
    return redirect(url_for("admin.account") + "#your-email")


@bp.post("/account/devices/<int:device_id>/remove")
@admin_required
def remove_device(device_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    AdminDevice.query.filter_by(id=device_id, admin_id=current_user.id).delete()
    db.session.commit()
    flash("Device removed. It needs the password to sign in again.", "ok")
    return redirect(url_for("admin.account"))


@bp.post("/account/sign-out-everywhere")
@admin_required
def sign_out_everywhere():
    if not ConfirmForm().validate_on_submit():
        abort(400)
    accounts.end_all_sessions(current_user._get_current_object())
    return _sign_out("Signed out on every device.")
