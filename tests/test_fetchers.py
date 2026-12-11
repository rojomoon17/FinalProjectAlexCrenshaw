# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the news fetchers. requests.get is replaced with a fake, so no
network calls are made and no real API keys are used."""

import json
from datetime import datetime
from pathlib import Path

import pytest
import requests

from app.services import fetchers
from app.services.fetchers import (
    FetchError,
    NewsApiFetcher,
    build_query,
    is_web_url,
    parse_timestamp,
)

FIXTURES = Path(__file__).parent / "fixtures"
NEWSAPI_SAMPLE = json.loads((FIXTURES / "newsapi_sample.json").read_text(encoding="utf-8"))
SINCE = datetime(2024, 4, 10)


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


@pytest.fixture
def fake_requests(monkeypatch):
    """Replace requests.get; returns a dict where each call's arguments are recorded.
    Set calls["response"] (a FakeResponse or an exception) before fetching."""
    calls = {"response": FakeResponse(NEWSAPI_SAMPLE)}

    def _get(url, params=None, headers=None, timeout=None):
        calls.update(url=url, params=params, headers=headers, timeout=timeout)
        if isinstance(calls["response"], Exception):
            raise calls["response"]
        return calls["response"]

    monkeypatch.setattr(fetchers.requests, "get", _get)
    return calls


# --- Helpers ----------------------------------------------------------------

def test_build_query_adds_security_terms():
    assert build_query("cisco") == '"cisco" AND (vulnerability OR exploit OR ransomware OR breach OR CVE)'


@pytest.mark.parametrize(
    "value, expected",
    [
        ("2024-04-12T14:30:00Z", datetime(2024, 4, 12, 14, 30)),
        ("2024-04-12T16:30:00+02:00", datetime(2024, 4, 12, 14, 30)),  # converted to UTC
        ("not a date", None),
        (None, None),
    ],
)
def test_parse_timestamp(value, expected):
    assert parse_timestamp(value) == expected


@pytest.mark.parametrize(
    "url, ok",
    [
        ("https://example.com/a", True),
        ("http://example.com", True),
        ("javascript:alert(1)", False),
        ("data:text/html,hi", False),
        ("ftp://example.com", False),
        ("https://", False),
        ("", False),
    ],
)
def test_is_web_url(url, ok):
    assert is_web_url(url) is ok


# --- NewsAPI ----------------------------------------------------------------

def test_newsapi_converts_articles(fake_requests):
    articles = NewsApiFetcher("secret-key").fetch("q", SINCE)

    first = articles[0]
    assert first.url == "https://news.example.com/panos-cve-2024-3400"
    assert first.title == "Attackers exploit PAN-OS flaw CVE-2024-3400"
    assert first.source_name == "Example Security News"
    assert first.published_at == datetime(2024, 4, 12, 14, 30)
    assert "CVE-2024-3400" in first.content
    assert articles[1].content == ""  # null content becomes an empty string


def test_newsapi_skips_removed_and_non_web_urls(fake_requests):
    urls = [a.url for a in NewsApiFetcher("secret-key").fetch("q", SINCE)]
    assert urls == [
        "https://news.example.com/panos-cve-2024-3400",
        "https://tech.example.org/ransomware-hospitals",
    ]


def test_newsapi_sends_key_in_header_not_url(fake_requests):
    NewsApiFetcher("secret-key").fetch("my query", SINCE)

    assert fake_requests["headers"] == {"X-Api-Key": "secret-key"}
    assert "secret-key" not in str(fake_requests["params"])
    assert fake_requests["params"]["q"] == "my query"
    assert fake_requests["params"]["from"] == "2024-04-10T00:00:00"
    assert fake_requests["timeout"] == 10


def test_newsapi_missing_key(fake_requests):
    with pytest.raises(FetchError, match="NEWSAPI_KEY"):
        NewsApiFetcher("").fetch("q", SINCE)
    assert "url" not in fake_requests  # no request was made


def test_newsapi_error_response(fake_requests):
    fake_requests["response"] = FakeResponse(
        {"status": "error", "code": "apiKeyInvalid", "message": "Your API key is invalid."}, 401
    )
    with pytest.raises(FetchError, match="apiKeyInvalid") as error:
        NewsApiFetcher("secret-key").fetch("q", SINCE)
    assert "secret-key" not in str(error.value)


@pytest.mark.parametrize(
    "response",
    [requests.ConnectionError("down"), requests.Timeout("slow"), FakeResponse(ValueError("not json"), 502)],
)
def test_newsapi_network_and_format_failures(fake_requests, response):
    fake_requests["response"] = response
    with pytest.raises(FetchError):
        NewsApiFetcher("secret-key").fetch("q", SINCE)
