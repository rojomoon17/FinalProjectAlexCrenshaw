# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Registration, login and logout."""

from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import LoginForm, RegisterForm
from app.models import User

bp = Blueprint("auth", __name__)


def _safe_next_url(target):
    """Only allow redirects to a path on this site after login.

    Without this check, a link like /login?next=https://evil.example would send
    the user to another site right after they log in (an "open redirect").
    """
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    if urlsplit(target).netloc:
        return None
    return target


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = RegisterForm()
    if form.validate_on_submit():
        user = User(username=form.username.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.scalar(db.select(User).filter_by(username=form.username.data))
        if user is None or not user.check_password(form.password.data):
            # Same message either way, so the page doesn't reveal which usernames exist.
            flash("Invalid username or password.", "error")
            return render_template("auth/login.html", form=form), 401

        login_user(user)
        flash(f"Welcome back, {user.username}.", "success")
        return redirect(_safe_next_url(request.args.get("next")) or url_for("main.index"))

    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # POST only (with a CSRF token), so another site can't log users out with a link.
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.index"))
