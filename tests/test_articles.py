# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the article detail page."""

import pytest

from app.extensions import db
from tests.conftest import add_article, add_kev, follow_topic, login


@pytest.fixture
def alice(client, make_user):
    user = make_user("alice")
    follow_topic(user, "cisco")
    login(client, "alice")
    return user


def test_detail_requires_login(client):
    assert client.get("/articles/1").status_code == 302


def test_detail_shows_kev_details_for_listed_cves(client, alice):
    add_kev("CVE-2023-20198", vendor="Cisco", product="IOS XE")
    article = add_article("https://x/1", "Cisco IOS XE attacks", topics=["cisco"],
                          cves=["CVE-2023-20198", "CVE-2099-0001"])

    page = client.get(f"/articles/{article.id}").get_data(as_text=True)

    assert "Cisco IOS XE attacks" in page
    assert "Actively exploited" in page
    assert "In CISA KEV" in page and "Cisco / IOS XE" in page
    assert "CVE-2099-0001" in page and "Not in KEV catalog" in page


def test_detail_shows_weakness_and_reference_links(client, alice):
    entry = add_kev("CVE-2024-3400", vendor="Palo Alto Networks", product="PAN-OS")
    entry.cwes = "CWE-77"
    entry.notes = "https://vendor.example/advisory ; javascript:alert(1)"
    db.session.commit()
    article = add_article("https://x/3", "Firewall flaw", topics=["cisco"], cves=["CVE-2024-3400"])

    page = client.get(f"/articles/{article.id}").get_data(as_text=True)

    assert "https://cwe.mitre.org/data/definitions/77.html" in page
    assert 'href="https://vendor.example/advisory"' in page
    assert "javascript:" not in page


def test_detail_without_cves_explains_limitation(client, alice):
    article = add_article("https://x/2", "A Cisco zero-day", topics=["cisco"])

    page = client.get(f"/articles/{article.id}").get_data(as_text=True)

    assert "No CVE IDs were found" in page
    assert "Actively exploited" not in page


def test_detail_of_article_outside_your_topics_is_404(client, alice, make_user):
    bob = make_user("bob")
    follow_topic(bob, "microsoft")
    hidden = add_article("https://x/ms", "Microsoft story", topics=["microsoft"])

    assert client.get(f"/articles/{hidden.id}").status_code == 404


def test_detail_of_missing_article_is_404(client, alice):
    assert client.get("/articles/9999").status_code == 404


def test_feed_links_to_detail(client, alice):
    article = add_article("https://x/1", "Linked story", topics=["cisco"])

    assert f'href="/articles/{article.id}"' in client.get("/feed/").get_data(as_text=True)
