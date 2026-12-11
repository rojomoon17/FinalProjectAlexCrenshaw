# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""The scheduled news fetch: ask the news provider about every followed topic,
store new articles, and record the CVE IDs mentioned in them.

This is the ONLY code that calls a news API. Pages and MCP tools read the stored
articles, so the API quota (100 requests/day) is spent only here.
"""

from dataclasses import dataclass, field
from datetime import timedelta

from flask import current_app

from app.extensions import db
from app.models import Article, ArticleCve, SyncLog, Topic, utcnow
from app.services.cves import extract_cves
from app.services.fetchers import FetchError, build_query, get_fetcher

# How far back the first fetch of a new topic looks.
FIRST_FETCH_DAYS = 7
# Later fetches start this long before the previous fetch. NewsAPI's free plan shows
# articles 24 hours late, so without the overlap an article published just before
# one fetch would appear in the API too late to be caught. Repeats are skipped by URL.
OVERLAP = timedelta(days=2)


@dataclass
class FetchSummary:
    fetched: list = field(default_factory=list)  # topic names fetched this run
    skipped: list = field(default_factory=list)  # fetched too recently
    errors: list = field(default_factory=list)  # "topic: message"
    new_articles: int = 0


def fetch_window_start(topic, now):
    """The `since` time to request for this topic."""
    first_fetch_start = now - timedelta(days=FIRST_FETCH_DAYS)
    if topic.last_fetched_at is None:
        return first_fetch_start
    return max(first_fetch_start, topic.last_fetched_at - OVERLAP)


def store_articles(topic, fetched_articles, provider):
    """Save new articles (with their CVE IDs) and link every article to `topic`.
    Returns how many articles were new. Does not commit."""
    new_count = 0
    for item in fetched_articles:
        article = db.session.scalar(db.select(Article).filter_by(url=item.url))
        if article is None:
            article = Article(
                url=item.url,
                title=item.title,
                source_name=item.source_name,
                published_at=item.published_at,
                description=item.description,
                snippet=item.content[:500],
                provider=provider,
            )
            for cve_id in extract_cves(" ".join([item.title, item.description, item.content])):
                article.cves.append(ArticleCve(cve_id=cve_id))
            db.session.add(article)
            new_count += 1

        if topic not in article.topics:
            article.topics.append(topic)
    return new_count


def run_fetch(fetcher=None, now=None, force=False):
    """Fetch every topic that at least one user follows. A topic fetched within
    FETCH_MIN_INTERVAL_HOURS is skipped unless force=True. One topic failing
    doesn't stop the others. Returns a FetchSummary."""
    fetcher = fetcher or get_fetcher(current_app.config)
    now = now or utcnow()
    min_interval = timedelta(hours=current_app.config["FETCH_MIN_INTERVAL_HOURS"])
    summary = FetchSummary()

    followed_topics = db.session.scalars(
        db.select(Topic).where(Topic.followers.any()).order_by(Topic.name)
    ).all()

    for topic in followed_topics:
        if not force and topic.last_fetched_at and now - topic.last_fetched_at < min_interval:
            summary.skipped.append(topic.name)
            continue

        try:
            results = fetcher.fetch(build_query(topic.name), fetch_window_start(topic, now))
        except FetchError as error:
            summary.errors.append(f"{topic.name}: {error}")
            continue

        summary.new_articles += store_articles(topic, results, fetcher.name)
        topic.last_fetched_at = now
        db.session.commit()  # save each topic as it finishes
        summary.fetched.append(topic.name)

    message = f"fetched {len(summary.fetched)}, skipped {len(summary.skipped)}"
    if summary.errors:
        message += "; errors: " + " | ".join(summary.errors)
    db.session.add(
        SyncLog(job="fetch", provider=fetcher.name, ok=not summary.errors,
                count=summary.new_articles, message=message[:500])
    )
    db.session.commit()
    return summary
