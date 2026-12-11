# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for registration, login, logout, CSRF and the safe-redirect check."""

import pytest

from app.extensions import db
from app.models import User
from app.routes.auth import _safe_next_url
from tests.conftest import get_csrf_token, login


def register(client, username, password="password123", confirm=None):
    return client.post(
        "/register",
        data={"username": username, "password": password, "confirm": confirm or password},
    )


def errors_in(response):
    return response.get_data(as_text=True)


# --- Registration -----------------------------------------------------------

def test_register_creates_user_with_hashed_password(client):
    response = register(client, "alice", "correct horse")

    assert response.status_code == 302
    assert response.headers["Location"] == "/login"
    user = db.session.scalar(db.select(User).filter_by(username="alice"))
    assert user is not None
    assert user.password_hash != "correct horse"
    assert "correct horse" not in user.password_hash
    assert user.check_password("correct horse")


def test_register_normalizes_username(client):
    register(client, "  Alice_1 ")

    assert db.session.scalar(db.select(User).filter_by(username="alice_1")) is not None


def test_register_rejects_duplicate_username_any_case(client, make_user):
    make_user("alice")

    response = register(client, "ALICE")

    assert response.status_code == 200  # form shown again
    assert "That username is taken." in errors_in(response)
    assert db.session.query(User).count() == 1


@pytest.mark.parametrize(
    "username, password, confirm, expected_error",
    [
        ("al", "password123", "password123", "between 3 and 30"),
        ("bad name!", "password123", "password123", "Use only letters, numbers and underscores."),
        ("alice", "short", "short", "between 8 and 128"),
        ("alice", "x" * 129, "x" * 129, "between 8 and 128"),
        ("alice", "password123", "different123", "Passwords must match."),
    ],
)
def test_register_validation_errors(client, username, password, confirm, expected_error):
    response = register(client, username, password, confirm)

    assert expected_error in errors_in(response)
    assert db.session.query(User).count() == 0


# --- Login / logout ---------------------------------------------------------

def test_login_success_shows_username(client, make_user):
    make_user("alice")

    response = login(client, "alice")

    assert response.status_code == 302
    assert "logged in as <strong>alice</strong>" in client.get("/").get_data(as_text=True)


def test_login_is_case_insensitive_for_username(client, make_user):
    make_user("alice")

    assert login(client, "Alice").status_code == 302


@pytest.mark.parametrize("username, password", [("alice", "wrongpassword"), ("nobody", "password123")])
def test_login_failure_gives_same_generic_message(client, make_user, username, password):
    make_user("alice")

    response = login(client, username, password)

    assert response.status_code == 401
    assert "Invalid username or password." in errors_in(response)


def test_login_ignores_external_next_url(client, make_user):
    make_user("alice")

    response = client.post(
        "/login?next=https://evil.example/phish",
        data={"username": "alice", "password": "password123"},
    )

    assert response.headers["Location"] == "/"


def test_login_follows_local_next_url(client, make_user):
    make_user("alice")

    response = client.post(
        "/login?next=/register", data={"username": "alice", "password": "password123"}
    )

    assert response.headers["Location"] == "/register"


def test_logout_requires_post(client, make_user):
    make_user("alice")
    login(client, "alice")

    assert client.get("/logout").status_code == 405

    client.post("/logout")
    assert "logged in as" not in client.get("/").get_data(as_text=True)


@pytest.mark.parametrize(
    "target, expected",
    [
        ("/feed", "/feed"),
        ("/feed?page=2", "/feed?page=2"),
        (None, None),
        ("", None),
        ("https://evil.example", None),
        ("//evil.example", None),
        ("/\\evil.example", None),
        ("javascript:alert(1)", None),
    ],
)
def test_safe_next_url(target, expected):
    assert _safe_next_url(target) == expected


# --- CSRF -------------------------------------------------------------------

def test_post_without_csrf_token_is_rejected(csrf_app):
    client = csrf_app.test_client()

    response = client.post(
        "/register", data={"username": "alice", "password": "password123", "confirm": "password123"}
    )

    assert response.status_code == 400
    assert db.session.query(User).count() == 0


def test_post_with_csrf_token_is_accepted(csrf_app):
    client = csrf_app.test_client()
    token = get_csrf_token(client, "/register")

    response = client.post(
        "/register",
        data={
            "csrf_token": token,
            "username": "alice",
            "password": "password123",
            "confirm": "password123",
        },
    )

    assert response.status_code == 302
    assert db.session.query(User).count() == 1
