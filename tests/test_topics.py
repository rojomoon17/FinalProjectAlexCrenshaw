# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for following/unfollowing topics, including per-user authorization."""

import pytest

from app.extensions import db
from app.models import Topic
from app.routes.topics import MAX_TOPICS_PER_USER
from tests.conftest import login


def follow(client, name):
    return client.post("/topics/", data={"name": name}, follow_redirects=True)


def topic_named(name):
    return db.session.scalar(db.select(Topic).filter_by(name=name))


@pytest.fixture
def alice(client, make_user):
    user = make_user("alice")
    login(client, "alice")
    return user


def test_topics_page_requires_login(client):
    response = client.get("/topics/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_follow_normalizes_name(client, alice):
    response = follow(client, "  Palo   ALTO ")

    assert "Now following &#34;palo alto&#34;" in response.get_data(as_text=True)
    assert [t.name for t in alice.topics] == ["palo alto"]


def test_two_users_share_one_topic_row(client, alice, make_user):
    follow(client, "cisco")
    bob = make_user("bob")
    client.post("/logout")
    login(client, "bob")

    follow(client, "Cisco")

    assert db.session.query(Topic).count() == 1
    assert topic_named("cisco").followers == [alice, bob]


def test_following_twice_is_rejected(client, alice):
    follow(client, "cisco")
    response = follow(client, "CISCO")

    assert "You already follow" in response.get_data(as_text=True)
    assert len(alice.topics) == 1


@pytest.mark.parametrize("bad_name", ['cisco" OR "x', "a", "x" * 41, "<script>", "(ransomware)", ""])
def test_invalid_topic_names_are_rejected(client, alice, bad_name):
    follow(client, bad_name)
    assert alice.topics == []


def test_topic_limit(client, alice):
    for number in range(MAX_TOPICS_PER_USER):
        follow(client, f"topic {number}")

    response = follow(client, "one too many")

    assert f"up to {MAX_TOPICS_PER_USER} topics" in response.get_data(as_text=True)
    assert len(alice.topics) == MAX_TOPICS_PER_USER


def test_unfollow(client, alice):
    follow(client, "cisco")
    topic_id = topic_named("cisco").id

    response = client.post(f"/topics/{topic_id}/unfollow")

    assert response.status_code == 302
    assert alice.topics == []
    assert topic_named("cisco") is not None  # the shared topic row stays


def test_unfollow_requires_post(client, alice):
    follow(client, "cisco")
    assert client.get(f"/topics/{topic_named('cisco').id}/unfollow").status_code == 405


# --- Per-user authorization -------------------------------------------------

def test_users_only_see_their_own_topics(client, alice, make_user):
    follow(client, "alice-only-topic")
    make_user("bob")
    client.post("/logout")
    login(client, "bob")

    page = client.get("/topics/").get_data(as_text=True)

    assert "alice-only-topic" not in page


def test_cannot_unfollow_someone_elses_topic(client, alice, make_user):
    follow(client, "cisco")
    topic_id = topic_named("cisco").id
    make_user("bob")
    client.post("/logout")
    login(client, "bob")

    response = client.post(f"/topics/{topic_id}/unfollow")

    assert response.status_code == 404
    assert [t.name for t in alice.topics] == ["cisco"]  # alice still follows it


def test_unfollow_unknown_topic_is_404(client, alice):
    assert client.post("/topics/9999/unfollow").status_code == 404
