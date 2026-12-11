# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for MCP token generation, lookup and revocation."""

import re

import pytest

from app.extensions import db
from app.services.mcp_tokens import find_user_by_token, generate_token, hash_token, revoke_token
from tests.conftest import login


@pytest.fixture
def alice(client, make_user):
    user = make_user("alice")
    login(client, "alice")
    return user


def token_from(page):
    return re.search(r'<pre class="token">([^<]+)</pre>', page).group(1)


def test_generate_shows_token_once_and_stores_only_hash(client, alice):
    response = client.post("/account/mcp-token")
    page = response.get_data(as_text=True)
    token = token_from(page)

    assert response.headers["Cache-Control"] == "no-store"
    assert len(token) >= 40
    db.session.refresh(alice)
    assert alice.mcp_token_hash == hash_token(token)
    assert token not in alice.mcp_token_hash
    # Visiting the page again never shows it.
    assert token not in client.get("/account/mcp-token").get_data(as_text=True)


def test_token_is_not_put_in_the_session_cookie(client, alice):
    response = client.post("/account/mcp-token")
    token = token_from(response.get_data(as_text=True))

    cookies = " ".join(response.headers.getlist("Set-Cookie"))
    assert token not in cookies


def test_token_finds_its_user(app, alice):
    token = generate_token(alice)

    assert find_user_by_token(token) == alice
    assert find_user_by_token(f"  {token}\n") == alice  # stray whitespace from .env
    assert find_user_by_token("wrong-token") is None
    assert find_user_by_token("") is None
    assert find_user_by_token(None) is None


def test_new_token_replaces_old(app, alice):
    old = generate_token(alice)
    new = generate_token(alice)

    assert find_user_by_token(old) is None
    assert find_user_by_token(new) == alice


def test_revoke(client, alice):
    token = generate_token(alice)

    client.post("/account/mcp-token/revoke")

    assert find_user_by_token(token) is None


def test_tokens_are_per_user(app, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    alice_token, bob_token = generate_token(alice), generate_token(bob)

    assert alice_token != bob_token
    assert find_user_by_token(alice_token) == alice
    assert find_user_by_token(bob_token) == bob
