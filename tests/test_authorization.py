# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Per-user authorization, checked across the whole app:

1. Every route except the public ones requires login. The route list is read
   from the app itself, so a new route that forgets @login_required fails here.
2. One user can't read or change another user's topics, articles or bookmarks:
   every attempt gets a 404 (the same as "doesn't exist") and changes nothing.
"""

import pytest

from app.extensions import db
from app.models import Bookmark
from app.services.bookmarks import save_bookmark
from tests.conftest import add_article, follow_topic, login

PUBLIC_ENDPOINTS = {"main.index", "auth.login", "auth.register", "static"}


def all_protected_routes(app):
    """(method, url) for every route outside PUBLIC_ENDPOINTS, with 1 for any id."""
    routes = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint in PUBLIC_ENDPOINTS:
            continue
        url = rule.rule
        for argument in rule.arguments:
            url = url.replace(f"<int:{argument}>", "1").replace(f"<{argument}>", "1")
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            routes.append((method, url))
    return routes


def test_every_non_public_route_requires_login(app, client):
    routes = all_protected_routes(app)
    assert len(routes) >= 8  # sanity check that the route list was read

    for method, url in routes:
        response = client.open(url, method=method)
        assert response.status_code == 302, f"{method} {url} did not require login"
        assert "/login" in response.headers["Location"]


@pytest.fixture
def alices_data(make_user):
    """Alice follows "acme widgets", has an article on it and a bookmark on that."""
    alice = make_user("alice")
    topic = follow_topic(alice, "acme widgets")
    article = add_article("https://x/acme", "Alice's acme story", topics=["acme widgets"])
    bookmark, _ = save_bookmark(alice.id, article.id, "alice's note")
    return {"alice": alice, "topic": topic, "article": article, "bookmark": bookmark}


@pytest.fixture
def bob_client(client, make_user):
    bob = make_user("bob")
    follow_topic(bob, "microsoft")  # bob has his own topic, just not alice's
    login(client, "bob")
    return client


@pytest.mark.parametrize(
    "method, url_template, data",
    [
        ("GET", "/articles/{article}", None),
        ("POST", "/bookmarks/article/{article}", {"note": "bob was here"}),
        ("POST", "/bookmarks/{bookmark}/edit", {"note": "bob was here"}),
        ("POST", "/bookmarks/{bookmark}/delete", None),
        ("POST", "/topics/{topic}/unfollow", None),
    ],
)
def test_other_users_objects_are_404(alices_data, bob_client, method, url_template, data):
    url = url_template.format(
        article=alices_data["article"].id,
        bookmark=alices_data["bookmark"].id,
        topic=alices_data["topic"].id,
    )

    response = bob_client.open(url, method=method, data=data)

    assert response.status_code == 404
    # Nothing of alice's changed:
    bookmarks = db.session.scalars(db.select(Bookmark)).all()
    assert [(b.user_id, b.note) for b in bookmarks] == [(alices_data["alice"].id, "alice's note")]
    assert [t.name for t in alices_data["alice"].topics] == ["acme widgets"]


def test_other_users_data_never_appears_in_pages(alices_data, bob_client):
    for url in ["/feed/", "/topics/", "/bookmarks/"]:
        page = bob_client.get(url).get_data(as_text=True)
        assert "acme" not in page, url  # neither her topic nor her article
        assert "alice&#39;s note" not in page and "alice's note" not in page, url
