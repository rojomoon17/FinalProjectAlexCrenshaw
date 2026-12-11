# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""News providers behind one interface.

Every provider is a NewsFetcher with a fetch(query, since) method that returns
FetchedArticle objects. The rest of the app only uses that interface, so it never
needs to know which provider the articles came from.
"""

import html
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests

# Added to every topic so searches return security stories, not e.g. Microsoft earnings.
SECURITY_TERMS = "(vulnerability OR exploit OR ransomware OR breach OR CVE)"

_HTML_TAG = re.compile(r"<[^>]*>")


class FetchError(Exception):
    """A provider request failed (network error, bad key, rate limit, bad response)."""


@dataclass
class FetchedArticle:
    """One article in the same shape whichever provider it came from."""

    url: str
    title: str
    source_name: str
    published_at: datetime | None  # UTC, no timezone attached (see models.utcnow)
    description: str
    content: str  # the provider's short excerpt; the free plans never give full text


def build_query(topic):
    """e.g. "cisco" -> '"cisco" AND (vulnerability OR exploit OR ...)'.

    Topics are validated to letters, digits, spaces and . + - before they get
    here, so they can't contain quotes that would break the query.
    """
    return f'"{topic}" AND {SECURITY_TERMS}'


def parse_timestamp(value):
    """Turn "2024-04-12T14:00:00Z" into a UTC datetime without a timezone, or None."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def is_web_url(url):
    """Only http(s) links are kept. Article URLs come from a third party and end up
    in <a href>, so a "javascript:" URL would be a cross-site scripting risk."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def clean(value, max_length):
    return (value or "").strip()[:max_length]


def strip_html(value):
    """Turn the HTML fragments some sources send (e.g. Google News descriptions like
    "<ol><li>Story one</li>...") into plain text: remove the tags, decode entities
    such as &amp; and &nbsp;, and squeeze the whitespace.

    This is only for readability. Safety doesn't depend on it: templates escape all
    article text anyway, so even text that still contains "<" can't run as HTML.
    """
    text = _HTML_TAG.sub(" ", value or "")
    return " ".join(html.unescape(text).split())


def clean_text(value, max_length):
    """Plain text from a provider's text field, cut to the column's size."""
    return strip_html(value)[:max_length]


def convert_articles(items):
    """Turn a provider's list of article JSON objects into FetchedArticles.

    NewsAPI and GNews happen to use the same field names for everything we need
    (title, url, description, content, publishedAt, source.name), so one function
    handles both. Unusable articles are skipped.
    """
    articles = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        url = clean(item.get("url"), 1000)
        title = clean_text(item.get("title"), 500)
        # NewsAPI keeps taken-down articles in results with the title "[Removed]".
        if not title or title == "[Removed]" or not is_web_url(url):
            continue
        articles.append(
            FetchedArticle(
                url=url,
                title=title,
                source_name=clean_text((item.get("source") or {}).get("name"), 200),
                published_at=parse_timestamp(item.get("publishedAt")),
                description=clean_text(item.get("description"), 2000),
                content=clean_text(item.get("content"), 2000),
            )
        )
    return articles


class NewsFetcher(ABC):
    name = "base"

    @abstractmethod
    def fetch(self, query, since):
        """Return a list of FetchedArticle published after `since` (a UTC datetime)
        that match `query`. Raise FetchError if the request fails."""


class NewsApiFetcher(NewsFetcher):
    """https://newsapi.org — free Developer plan: development use only, articles are
    delayed 24 hours, 100 requests per day, results limited to the last month."""

    name = "newsapi"
    URL = "https://newsapi.org/v2/everything"
    PAGE_SIZE = 50

    def __init__(self, api_key):
        self.api_key = api_key

    def fetch(self, query, since):
        if not self.api_key:
            raise FetchError("NEWSAPI_KEY is not set.")

        params = {
            "q": query,
            "from": since.strftime("%Y-%m-%dT%H:%M:%S"),
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": self.PAGE_SIZE,
        }
        # The key goes in a header, not the URL, so it never shows up in logs or errors.
        headers = {"X-Api-Key": self.api_key}

        try:
            response = requests.get(self.URL, params=params, headers=headers, timeout=10)
        except requests.RequestException as error:
            raise FetchError(f"NewsAPI request failed: {type(error).__name__}") from error

        try:
            data = response.json()
        except ValueError as error:
            raise FetchError(f"NewsAPI returned non-JSON (HTTP {response.status_code}).") from error

        if response.status_code != 200 or data.get("status") != "ok":
            # NewsAPI explains errors as {"status": "error", "code": ..., "message": ...}.
            raise FetchError(
                f"NewsAPI error (HTTP {response.status_code}): "
                f"{data.get('code', 'unknown')} - {str(data.get('message', ''))[:200]}"
            )

        return convert_articles(data.get("articles"))


class GNewsFetcher(NewsFetcher):
    """https://gnews.io — the fallback provider. Free plan: 100 requests per day,
    at most 10 articles per request, and a truncated content excerpt."""

    name = "gnews"
    URL = "https://gnews.io/api/v4/search"
    MAX_ARTICLES = 10  # the free plan's limit per request

    def __init__(self, api_key):
        self.api_key = api_key

    def fetch(self, query, since):
        if not self.api_key:
            raise FetchError("GNEWS_API_KEY is not set.")

        params = {
            "q": query,
            "lang": "en",
            "from": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sortby": "publishedAt",
            "max": self.MAX_ARTICLES,
            # GNews takes the key as a URL parameter, so the URL contains it. That's
            # why the error messages below never include the URL or the exception text.
            "apikey": self.api_key,
        }

        try:
            response = requests.get(self.URL, params=params, timeout=10)
        except requests.RequestException as error:
            raise FetchError(f"GNews request failed: {type(error).__name__}") from error

        try:
            data = response.json()
        except ValueError as error:
            raise FetchError(f"GNews returned non-JSON (HTTP {response.status_code}).") from error

        if response.status_code != 200 or not isinstance(data, dict) or "errors" in data:
            errors = data.get("errors") if isinstance(data, dict) else None
            raise FetchError(f"GNews error (HTTP {response.status_code}): {str(errors)[:200]}")

        return convert_articles(data.get("articles"))


def get_fetcher(config):
    """Pick the provider named by NEWS_PROVIDER ("newsapi" or "gnews")."""
    provider = config.get("NEWS_PROVIDER", "newsapi").strip().lower()
    if provider == "newsapi":
        return NewsApiFetcher(config.get("NEWSAPI_KEY", ""))
    if provider == "gnews":
        return GNewsFetcher(config.get("GNEWS_API_KEY", ""))
    raise ValueError(f"Unknown NEWS_PROVIDER {provider!r}; use 'newsapi' or 'gnews'.")
