# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Shared pytest fixtures. Every test gets a fresh in-memory database, and no
test touches the network or the real instance/ database."""

import re

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import User


class CsrfTestConfig(TestConfig):
    """Same as TestConfig but with CSRF protection ON, for the tests that check it."""

    WTF_CSRF_ENABLED = True


def _make_app(config_class):
    app = create_app(config_class)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def app():
    yield from _make_app(TestConfig)


@pytest.fixture
def csrf_app():
    yield from _make_app(CsrfTestConfig)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    """Create a user directly in the database: make_user("alice")."""

    def _make_user(username, password="password123"):
        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    return _make_user


def login(client, username, password="password123"):
    """Log a test client in through the real login form."""
    return client.post("/login", data={"username": username, "password": password})


def get_csrf_token(client, url):
    """Load a page and pull the CSRF token out of its form, like a browser would."""
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)
