# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for bookmarks, including per-user authorization."""

import pytest

from app.extensions import db
from app.models import Bookmark
from app.services.bookmarks import BookmarkError, save_bookmark
from tests.conftest import add_article, follow_topic, login


@pytest.fixture
def alice(client, make_user):
    user = make_user("alice")
    follow_topic(user, "cisco")
    login(client, "alice")
    return user


@pytest.fixture
def article(alice):
    return add_article("https://x/1", "Cisco story", topics=["cisco"])


def bookmarks_of(user):
    return db.session.scalars(db.select(Bookmark).filter_by(user_id=user.id)).all()


def switch_to_bob(client, make_user):
    bob = make_user("bob")
    client.post("/logout")
    login(client, "bob")
    return bob


# --- Saving -----------------------------------------------------------------

def test_bookmark_pages_require_login(client):
    assert client.get("/bookmarks/").status_code == 302
    assert client.post("/bookmarks/article/1").status_code == 302


def test_save_and_update_note(client, alice, article):
    client.post(f"/bookmarks/article/{article.id}", data={"note": "  check patch  "})
    client.post(f"/bookmarks/article/{article.id}", data={"note": "patched"})

    saved = bookmarks_of(alice)
    assert len(saved) == 1  # saving again updates, never duplicates
    assert saved[0].note == "patched"


def test_note_too_long_is_rejected(client, alice, article):
    client.post(f"/bookmarks/article/{article.id}", data={"note": "x" * 501})
    assert bookmarks_of(alice) == []


def test_cannot_bookmark_article_outside_your_topics(client, alice, make_user):
    hidden = add_article("https://x/ms", "Microsoft story", topics=["microsoft"])

    response = client.post(f"/bookmarks/article/{hidden.id}", data={"note": ""})

    assert response.status_code == 404
    assert bookmarks_of(alice) == []


def test_bookmark_missing_article_is_404(client, alice):
    assert client.post("/bookmarks/article/9999", data={"note": ""}).status_code == 404


def test_article_page_shows_bookmark_state(client, alice, article):
    page = client.get(f"/articles/{article.id}").get_data(as_text=True)
    assert "Bookmark this article" in page

    client.post(f"/bookmarks/article/{article.id}", data={"note": "my note"})
    page = client.get(f"/articles/{article.id}").get_data(as_text=True)
    assert "Bookmarked" in page and "my note" in page


# --- Listing, editing, deleting ---------------------------------------------

def test_list_shows_only_own_bookmarks(client, alice, article, make_user):
    save_bookmark(alice.id, article.id, "alice's private note")
    switch_to_bob(client, make_user)

    page = client.get("/bookmarks/").get_data(as_text=True)

    assert "No bookmarks yet" in page
    assert "private note" not in page


def test_edit_and_delete_own_bookmark(client, alice, article):
    bookmark, _ = save_bookmark(alice.id, article.id, "old")

    client.post(f"/bookmarks/{bookmark.id}/edit", data={"note": "new"})
    assert bookmarks_of(alice)[0].note == "new"

    client.post(f"/bookmarks/{bookmark.id}/delete")
    assert bookmarks_of(alice) == []


def test_cannot_edit_or_delete_someone_elses_bookmark(client, alice, article, make_user):
    bookmark, _ = save_bookmark(alice.id, article.id, "alice's note")
    switch_to_bob(client, make_user)

    assert client.post(f"/bookmarks/{bookmark.id}/edit", data={"note": "hacked"}).status_code == 404
    assert client.post(f"/bookmarks/{bookmark.id}/delete").status_code == 404

    assert bookmarks_of(alice)[0].note == "alice's note"  # unchanged


def test_edit_and_delete_require_post(client, alice, article):
    bookmark, _ = save_bookmark(alice.id, article.id)
    assert client.get(f"/bookmarks/{bookmark.id}/edit").status_code == 405
    assert client.get(f"/bookmarks/{bookmark.id}/delete").status_code == 405


def test_note_is_escaped(client, alice, article):
    save_bookmark(alice.id, article.id, "<img src=x onerror=alert(1)>")

    page = client.get("/bookmarks/").get_data(as_text=True)

    assert "<img src=x" not in page
    assert "&lt;img src=x" in page


# --- The shared service function (also used by the MCP server) ---------------

def test_save_bookmark_reports_created_then_updated(app, alice, article):
    _, created = save_bookmark(alice.id, article.id, "a")
    _, created_again = save_bookmark(alice.id, article.id, "b")
    assert created is True and created_again is False


@pytest.mark.parametrize("note", ["x" * 501])
def test_save_bookmark_rejects_long_note(app, alice, article, note):
    with pytest.raises(BookmarkError, match="at most 500"):
        save_bookmark(alice.id, article.id, note)


def test_save_bookmark_rejects_invisible_article(app, alice, make_user):
    hidden = add_article("https://x/ms", topics=["microsoft"])
    with pytest.raises(BookmarkError, match="not found"):
        save_bookmark(alice.id, hidden.id)
