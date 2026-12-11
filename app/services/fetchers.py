# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""News providers behind one interface.

Every provider is a NewsFetcher with a fetch(query, since) method that returns
FetchedArticle objects. The rest of the app only uses that interface, so it never
needs to know which provider the articles came from.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests

# Added to every topic so searches return security stories, not e.g. Microsoft earnings.
SECURITY_TERMS = "(vulnerability OR exploit OR ransomware OR breach OR CVE)"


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

        return [article for article in map(self._convert, data.get("articles") or []) if article]

    @staticmethod
    def _convert(item):
        """NewsAPI article JSON -> FetchedArticle, or None if it's unusable."""
        if not isinstance(item, dict):
            return None
        url = clean(item.get("url"), 1000)
        title = clean(item.get("title"), 500)
        # NewsAPI keeps taken-down articles in results with the title "[Removed]".
        if not title or title == "[Removed]" or not is_web_url(url):
            return None
        return FetchedArticle(
            url=url,
            title=title,
            source_name=clean((item.get("source") or {}).get("name"), 200),
            published_at=parse_timestamp(item.get("publishedAt")),
            description=clean(item.get("description"), 2000),
            content=clean(item.get("content"), 2000),
        )
