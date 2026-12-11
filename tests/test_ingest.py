# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the fetch-and-store job, using a fake news provider."""

from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models import Article, ArticleCve, SyncLog, Topic
from app.services import ingest
from app.services.fetchers import FetchedArticle, FetchError, NewsFetcher
from app.services.ingest import run_fetch

NOW = datetime(2026, 1, 10, 12, 0)


def make_article(url, title="Title", description="", content="", published=NOW):
    return FetchedArticle(url=url, title=title, source_name="Src", published_at=published,
                          description=description, content=content)


class FakeFetcher(NewsFetcher):
    """Returns canned articles per topic and records each call."""

    name = "fake"

    def __init__(self, results):
        self.results = results  # {"topic": [FetchedArticle] or FetchError}
        self.calls = []

    def fetch(self, query, since):
        topic = query.split('"')[1]  # build_query puts the topic in quotes
        self.calls.append((topic, since))
        result = self.results.get(topic, [])
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def follow(make_user):
    """follow("cisco", "ransomware") -> a user following those topics."""

    def _follow(*names, username="alice"):
        user = make_user(username)
        for name in names:
            topic = db.session.scalar(db.select(Topic).filter_by(name=name)) or Topic(name=name)
            user.topics.append(topic)
        db.session.commit()
        return user

    return _follow


def topic(name):
    return db.session.scalar(db.select(Topic).filter_by(name=name))


def test_only_followed_topics_are_fetched(follow):
    follow("cisco")
    db.session.add(Topic(name="orphan"))  # nobody follows this one
    db.session.commit()
    fetcher = FakeFetcher({})

    run_fetch(fetcher, now=NOW)

    assert [name for name, _ in fetcher.calls] == ["cisco"]


def test_new_articles_are_stored_with_cves(follow):
    follow("cisco")
    fetcher = FakeFetcher({"cisco": [
        make_article("https://a.example/1", title="Cisco bug CVE-2023-20198",
                     content="also cve-2023-20273 " + "x" * 600),
        make_article("https://a.example/2", title="No IDs here"),
    ]})

    summary = run_fetch(fetcher, now=NOW)

    assert summary.new_articles == 2
    first = db.session.scalar(db.select(Article).filter_by(url="https://a.example/1"))
    assert sorted(c.cve_id for c in first.cves) == ["CVE-2023-20198", "CVE-2023-20273"]
    assert len(first.snippet) == 500
    assert first.provider == "fake"
    assert first.topics == [topic("cisco")]
    assert topic("cisco").last_fetched_at == NOW


def test_same_url_is_stored_once_and_linked_to_each_topic(follow):
    follow("cisco", "ransomware")
    shared = make_article("https://a.example/shared", title="CVE-2024-3400")
    fetcher = FakeFetcher({"cisco": [shared], "ransomware": [shared]})

    run_fetch(fetcher, now=NOW)
    run_fetch(fetcher, now=NOW, force=True)  # fetching again adds nothing new

    assert db.session.query(Article).count() == 1
    assert db.session.query(ArticleCve).count() == 1
    article = db.session.scalar(db.select(Article))
    assert sorted(t.name for t in article.topics) == ["cisco", "ransomware"]


def test_recently_fetched_topic_is_skipped_unless_forced(app, follow):
    follow("cisco")
    fetcher = FakeFetcher({})
    run_fetch(fetcher, now=NOW)

    soon = NOW + timedelta(hours=app.config["FETCH_MIN_INTERVAL_HOURS"] - 1)
    summary = run_fetch(fetcher, now=soon)
    assert summary.skipped == ["cisco"] and len(fetcher.calls) == 1

    run_fetch(fetcher, now=soon, force=True)
    assert len(fetcher.calls) == 2


def test_fetch_window_first_time_and_with_overlap(follow):
    follow("cisco")
    fetcher = FakeFetcher({})

    run_fetch(fetcher, now=NOW)
    later = NOW + timedelta(days=1)
    run_fetch(fetcher, now=later)

    first_since, second_since = fetcher.calls[0][1], fetcher.calls[1][1]
    assert first_since == NOW - timedelta(days=ingest.FIRST_FETCH_DAYS)
    assert second_since == NOW - ingest.OVERLAP  # 2 days before the previous fetch


def test_one_failing_topic_does_not_stop_others(follow):
    follow("cisco", "microsoft")
    fetcher = FakeFetcher({
        "cisco": FetchError("NewsAPI error (HTTP 429): rateLimited"),
        "microsoft": [make_article("https://a.example/ms")],
    })

    summary = run_fetch(fetcher, now=NOW)

    assert summary.fetched == ["microsoft"]
    assert summary.errors == ["cisco: NewsAPI error (HTTP 429): rateLimited"]
    assert topic("cisco").last_fetched_at is None  # will be retried next run
    log = db.session.scalar(db.select(SyncLog).filter_by(job="fetch"))
    assert log.ok is False and log.count == 1 and "rateLimited" in log.message


def test_cli_fetch_news(app, follow, monkeypatch):
    follow("cisco")
    monkeypatch.setattr(ingest, "get_fetcher",
                        lambda config: FakeFetcher({"cisco": [make_article("https://a.example/1")]}))

    result = app.test_cli_runner().invoke(args=["fetch-news"])

    assert result.exit_code == 0
    assert "1 new article(s)" in result.output


def test_cli_clean_article_text(app):
    messy = Article(url="https://x/1", title="<b>Hi</b>", description="<li>One</li>",
                    snippet="a&amp;b", provider="test")
    tidy = Article(url="https://x/2", title="Fine", description=None, snippet=None, provider="test")
    db.session.add_all([messy, tidy])
    db.session.commit()

    result = app.test_cli_runner().invoke(args=["clean-article-text"])

    assert "Cleaned 1 article(s)." in result.output
    assert (messy.title, messy.description, messy.snippet) == ("Hi", "One", "a&b")
    assert tidy.description is None and tidy.snippet is None
