# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Bookmarks with notes. Every lookup is filtered by the logged-in user, and
someone else's bookmark gets the same 404 as one that doesn't exist."""

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from app.extensions import db
from app.forms import BookmarkForm
from app.services.bookmarks import BookmarkError, bookmarks_of, get_own_bookmark, save_bookmark
from app.services.queries import exploited_cves_for

bp = Blueprint("bookmarks", __name__, url_prefix="/bookmarks")


@bp.route("/")
@login_required
def index():
    bookmarks = bookmarks_of(current_user.id)
    exploited = exploited_cves_for([b.article_id for b in bookmarks])
    return render_template("bookmarks.html", bookmarks=bookmarks, exploited=exploited,
                           form=BookmarkForm())


@bp.route("/article/<int:article_id>", methods=["POST"])
@login_required
def save(article_id):
    """Create a bookmark for an article, or update its note (from the article page)."""
    form = BookmarkForm()
    if not form.validate_on_submit():
        flash("Note must be at most 500 characters.", "error")
        return redirect(url_for("articles.detail", article_id=article_id))
    try:
        _, created = save_bookmark(current_user.id, article_id, form.note.data)
    except BookmarkError:
        abort(404)
    flash("Bookmark saved." if created else "Bookmark note updated.", "success")
    return redirect(url_for("articles.detail", article_id=article_id))


@bp.route("/<int:bookmark_id>/edit", methods=["POST"])
@login_required
def edit(bookmark_id):
    bookmark = get_own_bookmark(current_user.id, bookmark_id)
    if bookmark is None:
        abort(404)
    form = BookmarkForm()
    if form.validate_on_submit():
        bookmark.note = form.note.data or ""
        db.session.commit()
        flash("Note updated.", "success")
    else:
        flash("Note must be at most 500 characters.", "error")
    return redirect(url_for("bookmarks.index"))


@bp.route("/<int:bookmark_id>/delete", methods=["POST"])
@login_required
def delete(bookmark_id):
    bookmark = get_own_bookmark(current_user.id, bookmark_id)
    if bookmark is None:
        abort(404)
    db.session.delete(bookmark)
    db.session.commit()
    flash("Bookmark removed.", "success")
    return redirect(url_for("bookmarks.index"))
