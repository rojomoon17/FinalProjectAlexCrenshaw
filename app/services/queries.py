# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Database queries shared by the web pages and the MCP server.

The most important rule lives here: a user may only see an article if it was
found for at least one topic THEY follow. Every page and MCP tool that shows
articles starts from visible_articles(), so that rule is written exactly once.
"""

from datetime import timedelta

from app.extensions import db
from app.models import Article, ArticleCve, KevEntry, SyncLog, Topic, User, utcnow
from app.services.cves import extract_cves


def visible_articles(user_id):
    """A SELECT of the articles this user is allowed to see."""
    return db.select(Article).where(
        Article.topics.any(Topic.followers.any(User.id == user_id))
    )


def is_actively_exploited():
    """SQL condition: the article mentions at least one CVE in the KEV catalog.
    Worked out at query time, so a CVE that CISA adds later flags old articles too."""
    return Article.cves.any(ArticleCve.cve_id.in_(db.select(KevEntry.cve_id)))


def feed_query(user_id, search=None, topic_id=None, exploited_only=False, days=None, now=None):
    """The user's feed with optional filters, newest first."""
    query = visible_articles(user_id)

    if search:
        # icontains = case-insensitive "contains"; autoescape makes % and _ match
        # literally instead of acting as SQL wildcards.
        matches = (
            Article.title.icontains(search, autoescape=True)
            | Article.description.icontains(search, autoescape=True)
        )
        # If the search contains a CVE ID, also match articles linked to it. Their
        # CVE IDs were also found in the excerpt, which the text search can't see.
        cve_ids = extract_cves(search)
        if cve_ids:
            matches = matches | Article.cves.any(ArticleCve.cve_id.in_(cve_ids))
        query = query.where(matches)
    if topic_id:
        query = query.where(Article.topics.any(Topic.id == topic_id))
    if exploited_only:
        query = query.where(is_actively_exploited())
    if days:
        query = query.where(Article.published_at >= (now or utcnow()) - timedelta(days=days))

    return query.order_by(Article.published_at.desc().nulls_last(), Article.id.desc())


def count_rows(query):
    """How many rows a SELECT would return (without loading them)."""
    return db.session.scalar(
        db.select(db.func.count()).select_from(query.order_by(None).subquery())
    )


def get_visible_article(user_id, article_id):
    """One article if this user may see it, else None (callers turn None into 404)."""
    return db.session.scalar(visible_articles(user_id).where(Article.id == article_id))


def exploited_cves_for(article_ids):
    """{article_id: [KEV-listed CVE IDs]} for the given articles."""
    if not article_ids:
        return {}
    rows = db.session.execute(
        db.select(ArticleCve.article_id, ArticleCve.cve_id)
        .join(KevEntry, KevEntry.cve_id == ArticleCve.cve_id)
        .where(ArticleCve.article_id.in_(list(article_ids)))
        .order_by(ArticleCve.cve_id)
    )
    result = {}
    for article_id, cve_id in rows:
        result.setdefault(article_id, []).append(cve_id)
    return result


def own_topics_of(article, user):
    """The article's topics that this user follows. Never show the others: they
    would reveal what OTHER users follow (articles are shared between users)."""
    followed_ids = {topic.id for topic in user.topics}
    return sorted((t for t in article.topics if t.id in followed_ids), key=lambda t: t.name)


def last_successful_fetch():
    """When news was last fetched successfully (or None)."""
    return db.session.scalar(
        db.select(SyncLog.ran_at).filter_by(job="fetch", ok=True).order_by(SyncLog.ran_at.desc())
    )
