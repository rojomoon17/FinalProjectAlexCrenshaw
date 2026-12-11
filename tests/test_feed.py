# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the feed page and the shared queries behind it, including
per-user visibility and the "actively exploited" flag."""

from datetime import timedelta

import pytest

from app.models import utcnow
from app.services.queries import feed_query, get_visible_article, visible_articles
from app.extensions import db
from tests.conftest import add_article, add_kev, follow_topic, login


@pytest.fixture
def alice(client, make_user):
    user = make_user("alice")
    follow_topic(user, "cisco")
    login(client, "alice")
    return user


def feed(client, **params):
    return client.get("/feed/", query_string=params).get_data(as_text=True)


# --- Visibility (per-user authorization) ------------------------------------

def test_feed_requires_login(client):
    assert client.get("/feed/").status_code == 302


def test_only_articles_from_followed_topics_are_visible(client, alice, make_user):
    bob = make_user("bob")
    follow_topic(bob, "microsoft")
    add_article("https://x/cisco", "Cisco story", topics=["cisco"])
    add_article("https://x/ms", "Microsoft story", topics=["microsoft"])
    add_article("https://x/none", "Nobody's story", topics=["orphan"])

    page = feed(client)

    assert "Cisco story" in page
    assert "Microsoft story" not in page
    assert "Nobody&#39;s story" not in page and "Nobody's story" not in page


def test_visible_articles_query_directly(app, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    follow_topic(alice, "cisco")
    follow_topic(bob, "microsoft")
    cisco = add_article("https://x/cisco", topics=["cisco"])
    ms = add_article("https://x/ms", topics=["microsoft"])

    assert db.session.scalars(visible_articles(alice.id)).all() == [cisco]
    assert get_visible_article(alice.id, cisco.id) == cisco
    assert get_visible_article(alice.id, ms.id) is None  # exists, but not hers


def test_article_matching_two_followed_topics_is_listed_once(client, alice):
    follow_topic(alice, "ransomware")
    add_article("https://x/both", "Shared story", topics=["cisco", "ransomware"])

    assert feed(client).count("Shared story") == 1


def test_other_users_topic_names_are_not_shown(client, alice, make_user):
    bob = make_user("bob")
    follow_topic(bob, "bobs secret project")
    add_article("https://x/both", "Shared story", topics=["cisco", "bobs secret project"])

    page = feed(client)

    assert "Shared story" in page
    assert "bobs secret project" not in page


# --- Actively exploited flag ------------------------------------------------

def test_exploited_filter_and_badge(client, alice):
    add_kev("CVE-2023-20198", "Cisco", "IOS XE")
    add_article("https://x/kev", "Exploited one", topics=["cisco"], cves=["CVE-2023-20198"])
    add_article("https://x/notkev", "Not in KEV", topics=["cisco"], cves=["CVE-2099-0001"])
    add_article("https://x/nocve", "No CVE", topics=["cisco"])

    page = feed(client, exploited="y")

    assert "Exploited one" in page
    assert "Not in KEV" not in page and "No CVE" not in page
    assert page.count('class="badge badge-danger"') == 1


def test_flag_badge_only_on_kev_articles(app, alice):
    add_kev("CVE-2023-20198")
    flagged = add_article("https://x/kev", topics=["cisco"], cves=["CVE-2023-20198"])
    add_article("https://x/notkev", topics=["cisco"], cves=["CVE-2099-0001"])

    exploited = db.session.scalars(feed_query(alice.id, exploited_only=True)).all()

    assert exploited == [flagged]


def test_cve_added_to_kev_later_flags_existing_article(app, alice):
    article = add_article("https://x/later", topics=["cisco"], cves=["CVE-2024-3400"])
    assert db.session.scalars(feed_query(alice.id, exploited_only=True)).all() == []

    add_kev("CVE-2024-3400")  # e.g. the next daily KEV sync

    assert db.session.scalars(feed_query(alice.id, exploited_only=True)).all() == [article]


# --- Search and filters -----------------------------------------------------

def test_search_title_and_description(client, alice):
    add_article("https://x/1", "Router flaw", topics=["cisco"])
    add_article("https://x/2", "Other", topics=["cisco"], description="router botnet grows")
    add_article("https://x/3", "Unrelated", topics=["cisco"])

    page = feed(client, q="ROUTER")

    assert "Router flaw" in page and "Other" in page and "Unrelated" not in page


def test_search_for_a_cve_id_finds_articles_citing_it(client, alice):
    # The ID was found in the excerpt, so it isn't in the title or description.
    add_article("https://x/1", "Router flaw", topics=["cisco"], cves=["CVE-2023-20198"])
    add_article("https://x/2", "Something else", topics=["cisco"])

    page = feed(client, q="CVE-2023-20198")

    assert "Router flaw" in page and "Something else" not in page


def test_search_percent_is_literal_not_wildcard(client, alice):
    add_article("https://x/1", "Patch rate 100%", topics=["cisco"])
    add_article("https://x/2", "Something else", topics=["cisco"])

    page = feed(client, q="%")

    assert "Patch rate 100%" in page and "Something else" not in page


def test_topic_filter(client, alice):
    ransomware = follow_topic(alice, "ransomware")
    add_article("https://x/1", "Cisco only", topics=["cisco"])
    add_article("https://x/2", "Ransomware only", topics=["ransomware"])

    page = feed(client, topic=ransomware.id)

    assert "Ransomware only" in page and "Cisco only" not in page


def test_topic_filter_rejects_someone_elses_topic(client, alice, make_user):
    bob = make_user("bob")
    bobs_topic = follow_topic(bob, "microsoft")
    add_article("https://x/ms", "Microsoft story", topics=["microsoft"])

    page = feed(client, topic=bobs_topic.id)

    assert "Not a valid choice" in page
    assert "Microsoft story" not in page


def test_days_filter(client, alice):
    add_article("https://x/new", "Fresh news", topics=["cisco"], published=utcnow() - timedelta(hours=2))
    add_article("https://x/old", "Old news", topics=["cisco"], published=utcnow() - timedelta(days=10))

    assert "Old news" not in feed(client, days=7)
    assert "Old news" in feed(client, days=0)  # any time


def test_untrusted_article_html_is_escaped(client, alice):
    add_article("https://x/xss", "<script>alert(1)</script>", topics=["cisco"])

    page = feed(client)

    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_pagination_keeps_filters(client, alice):
    for number in range(30):
        add_article(f"https://x/{number}", f"Router story {number}", topics=["cisco"])

    page = feed(client, q="router", _external="1")

    assert "Page 1 of 2" in page
    assert "page=2" in page and "q=router" in page
    assert "_external" not in page
