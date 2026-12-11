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
    GNewsFetcher,
    NewsApiFetcher,
    build_query,
    get_fetcher,
    is_web_url,
    parse_timestamp,
    strip_html,
)

FIXTURES = Path(__file__).parent / "fixtures"
NEWSAPI_SAMPLE = json.loads((FIXTURES / "newsapi_sample.json").read_text(encoding="utf-8"))
GNEWS_SAMPLE = json.loads((FIXTURES / "gnews_sample.json").read_text(encoding="utf-8"))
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


# --- GNews ------------------------------------------------------------------

def test_gnews_converts_articles_and_drops_bad_urls(fake_requests):
    fake_requests["response"] = FakeResponse(GNEWS_SAMPLE)

    articles = GNewsFetcher("secret-key").fetch("q", SINCE)

    assert [a.source_name for a in articles] == ["Example Security News", "Example Tech Daily"]
    assert articles[0].published_at == datetime(2024, 4, 12, 14, 30)


def test_gnews_request_parameters(fake_requests):
    fake_requests["response"] = FakeResponse(GNEWS_SAMPLE)

    GNewsFetcher("secret-key").fetch("my query", SINCE)

    params = fake_requests["params"]
    assert fake_requests["url"] == "https://gnews.io/api/v4/search"
    assert params["q"] == "my query"
    assert params["from"] == "2024-04-10T00:00:00Z"
    assert params["max"] == 10
    assert params["apikey"] == "secret-key"


def test_gnews_missing_key(fake_requests):
    with pytest.raises(FetchError, match="GNEWS_API_KEY"):
        GNewsFetcher("").fetch("q", SINCE)
    assert "url" not in fake_requests


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse({"errors": ["You did not provide an API key."]}, 401),
        FakeResponse({"errors": {"q": "The query is invalid."}}, 400),
        FakeResponse({"errors": ["Too many requests."]}, 429),
        FakeResponse(ValueError("not json"), 502),
        requests.ConnectionError("https://gnews.io/api/v4/search?apikey=secret-key"),
    ],
)
def test_gnews_failures_never_leak_key(fake_requests, response):
    fake_requests["response"] = response

    with pytest.raises(FetchError) as error:
        GNewsFetcher("secret-key").fetch("q", SINCE)

    # GNews puts the key in the URL; requests' errors include the URL, so we
    # must never copy that text into our own error message.
    assert "secret-key" not in str(error.value)


# --- Both providers ---------------------------------------------------------

@pytest.mark.parametrize(
    "fetcher, sample",
    [(NewsApiFetcher("k"), NEWSAPI_SAMPLE), (GNewsFetcher("k"), GNEWS_SAMPLE)],
    ids=["newsapi", "gnews"],
)
def test_providers_produce_identical_articles(fake_requests, fetcher, sample):
    """The contract: the same stories from either provider come out identical,
    so the rest of the app can't tell (and doesn't care) which one is in use."""
    fake_requests["response"] = FakeResponse(sample)

    articles = fetcher.fetch("q", SINCE)

    assert [(a.url, a.title, a.source_name, a.published_at, a.description) for a in articles] == [
        (
            "https://news.example.com/panos-cve-2024-3400",
            "Attackers exploit PAN-OS flaw CVE-2024-3400",
            "Example Security News",
            datetime(2024, 4, 12, 14, 30),
            "TEST FIXTURE. Palo Alto Networks warns of active exploitation.",
        ),
        (
            "https://tech.example.org/ransomware-hospitals",
            "New ransomware group targets hospitals",
            "Example Tech Daily",
            datetime(2024, 4, 13, 8, 0),
            "TEST FIXTURE. No CVE ID in this one.",
        ),
    ]


@pytest.mark.parametrize(
    "provider, expected_class",
    [("newsapi", NewsApiFetcher), ("gnews", GNewsFetcher), (" GNews ", GNewsFetcher)],
)
def test_get_fetcher_follows_config(provider, expected_class):
    config = {"NEWS_PROVIDER": provider, "NEWSAPI_KEY": "a", "GNEWS_API_KEY": "b"}
    assert isinstance(get_fetcher(config), expected_class)


def test_get_fetcher_rejects_unknown_provider():
    with pytest.raises(ValueError, match="Unknown NEWS_PROVIDER"):
        get_fetcher({"NEWS_PROVIDER": "bing"})


# --- HTML in article text ------------------------------------------------------

@pytest.mark.parametrize("raw, plain", [
    ("<ol><li>F5 BIG-IP attacked</li><li>Cisco gateway</li></ol>", "F5 BIG-IP attacked Cisco gateway"),
    ("Tom &amp; Jerry&nbsp;patch <b>now</b>", "Tom & Jerry patch now"),
    ("  plain   text\n ", "plain text"),
    ("", ""),
    (None, ""),
])
def test_strip_html(raw, plain):
    assert strip_html(raw) == plain


def test_convert_articles_strips_html_from_text_fields():
    item = {"title": "<b>Bold</b> title", "url": "https://x/1", "source": {"name": "A &amp; B"},
            "description": "<ol><li>One</li></ol>", "content": "<p>Body</p>"}

    article = fetchers.convert_articles([item])[0]

    assert (article.title, article.source_name, article.description, article.content) == (
        "Bold title", "A & B", "One", "Body")
    assert article.url == "https://x/1"
