# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Saving and listing bookmarks. Used by the web pages AND the MCP tools
(save_bookmark, get_my_bookmarks), so both follow exactly the same rules."""

from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import Bookmark
from app.services.queries import get_visible_article

MAX_NOTE_LENGTH = 500


class BookmarkError(Exception):
    """The bookmark can't be saved (article not visible, or note too long)."""


def save_bookmark(user_id, article_id, note=""):
    """Bookmark an article for this user, or update the note if it's already
    bookmarked. Returns (bookmark, created) where created is True for a new one.

    Raises BookmarkError if the user can't see the article (it doesn't exist or
    isn't in their feed) or the note is too long. Commits on success.
    """
    note = (note or "").strip()
    if len(note) > MAX_NOTE_LENGTH:
        raise BookmarkError(f"Note must be at most {MAX_NOTE_LENGTH} characters.")

    if get_visible_article(user_id, article_id) is None:
        raise BookmarkError("Article not found.")

    bookmark = db.session.scalar(
        db.select(Bookmark).filter_by(user_id=user_id, article_id=article_id)
    )
    created = bookmark is None
    if created:
        bookmark = Bookmark(user_id=user_id, article_id=article_id)
        db.session.add(bookmark)
    bookmark.note = note
    db.session.commit()
    return bookmark, created


def bookmarks_of(user_id, limit=None):
    """This user's bookmarks, newest first, with their articles loaded."""
    query = (
        db.select(Bookmark)
        .filter_by(user_id=user_id)
        .options(selectinload(Bookmark.article))
        .order_by(Bookmark.created_at.desc(), Bookmark.id.desc())
    )
    if limit:
        query = query.limit(limit)
    return db.session.scalars(query).all()


def get_own_bookmark(user_id, bookmark_id):
    """A bookmark only if it belongs to this user, else None."""
    return db.session.scalar(db.select(Bookmark).filter_by(id=bookmark_id, user_id=user_id))
