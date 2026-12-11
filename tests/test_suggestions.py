# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for topic suggestions: the type-ahead list and the starter buttons."""

import re

import pytest

from app.services.suggestions import (
    COMMON_TOPICS,
    STARTER_TOPICS,
    is_valid_topic,
    starter_topics,
    top_kev_vendors,
    topic_suggestions,
)
from tests.conftest import add_kev, follow_topic, login


def datalist_options(page):
    datalist = re.search(r'<datalist id="topic-suggestions">(.*?)</datalist>', page, re.S).group(1)
    return re.findall(r'<option value="([^"]+)">', datalist)


@pytest.fixture
def alice(client, make_user):
    user = make_user("alice")
    login(client, "alice")
    return user


# --- The lists themselves -------------------------------------------------------

def test_every_hand_picked_topic_is_followable():
    # If one of these broke the TopicForm rules, clicking it would just show an error.
    for name in COMMON_TOPICS:
        assert is_valid_topic(name), name


def test_kev_vendors_ordered_by_count_and_cleaned(app):
    for number in range(3):
        add_kev(f"CVE-2024-{1000 + number}", vendor="Palo Alto  Networks")
    add_kev("CVE-2024-2000", vendor="Cisco")

    assert top_kev_vendors() == ["palo alto networks", "cisco"]


def test_kev_vendors_with_invalid_characters_are_dropped(app):
    add_kev("CVE-2024-1000", vendor="Zoho (ManageEngine)")
    add_kev("CVE-2024-1001", vendor='Bad "Quote" Inc')
    add_kev("CVE-2024-1002", vendor="D-Link")

    assert top_kev_vendors() == ["d-link"]


def test_suggestions_merge_sort_dedupe_and_exclude(app):
    add_kev("CVE-2024-1000", vendor="Cisco")  # also a hand-picked topic
    add_kev("CVE-2024-1001", vendor="SonicWall")

    suggestions = topic_suggestions(exclude=["ransomware"])

    assert suggestions == sorted(suggestions)
    assert suggestions.count("cisco") == 1
    assert "sonicwall" in suggestions
    assert "ransomware" not in suggestions


def test_starter_topics_hide_followed():
    assert starter_topics(exclude=["cisco"]) == [n for n in STARTER_TOPICS if n != "cisco"]


# --- The Topics page --------------------------------------------------------------

def test_page_has_typeahead_connected_to_field(client, alice):
    add_kev("CVE-2024-1000", vendor="SonicWall")

    page = client.get("/topics/").get_data(as_text=True)

    assert 'list="topic-suggestions"' in page
    options = datalist_options(page)
    assert "sonicwall" in options and "ransomware" in options


def test_followed_topics_left_out_of_both_lists(client, alice):
    follow_topic(alice, "cisco")

    page = client.get("/topics/").get_data(as_text=True)

    assert "cisco" not in datalist_options(page)
    assert "+ cisco" not in page
    assert "+ ransomware" in page


def test_other_users_topics_are_never_suggested(client, alice, make_user):
    bob = make_user("bob")
    follow_topic(bob, "bobs secret project")

    page = client.get("/topics/").get_data(as_text=True)

    assert "bobs secret project" not in page


def test_starter_button_follows_topic(client, alice):
    page = client.get("/topics/").get_data(as_text=True)
    assert '<input type="hidden" name="name" value="ransomware">' in page

    client.post("/topics/", data={"name": "ransomware"})

    assert [t.name for t in alice.topics] == ["ransomware"]


def test_starter_buttons_hidden_at_topic_limit(client, alice):
    from app.routes.topics import MAX_TOPICS_PER_USER

    for number in range(MAX_TOPICS_PER_USER):
        follow_topic(alice, f"topic {number}")

    assert "Popular topics to get started" not in client.get("/topics/").get_data(as_text=True)
