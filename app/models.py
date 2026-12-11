# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Database models.

Convention: every datetime is stored as UTC without a timezone (SQLite has no
timezone type), created with utcnow() below.
"""

from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utcnow():
    """Current time in UTC, timezone removed so SQLite stores it consistently."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Many-to-many link tables (no extra columns, so plain tables are enough)
# ---------------------------------------------------------------------------

# Which topics each user follows.
user_topics = db.Table(
    "user_topics",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
    db.Column("topic_id", db.Integer, db.ForeignKey("topics.id"), primary_key=True),
)

# Which topic searches returned each article. One article can match several topics.
article_topics = db.Table(
    "article_topics",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id"), primary_key=True),
    db.Column("topic_id", db.Integer, db.ForeignKey("topics.id"), primary_key=True),
)


# ---------------------------------------------------------------------------
# Users and what they follow
# ---------------------------------------------------------------------------

class User(UserMixin, db.Model):
    """UserMixin adds what Flask-Login needs (is_authenticated, get_id, ...)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    # SHA-256 hash of the user's MCP token; the token itself is never stored.
    mcp_token_hash = db.Column(db.String(64), unique=True, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    topics = db.relationship("Topic", secondary=user_topics, back_populates="followers")
    bookmarks = db.relationship("Bookmark", back_populates="user", cascade="all, delete-orphan")

    def set_password(self, password):
        # Werkzeug salts and hashes the password (scrypt); the plain text is never stored.
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f"<User {self.username}>"


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login calls this on each request to turn the ID saved in the
    session cookie back into a User (or None if that user no longer exists)."""
    return db.session.get(User, int(user_id))


class Topic(db.Model):
    """A search term such as "ransomware" or "cisco". Shared by every user who
    follows it, so each topic is fetched from the news API only once."""

    __tablename__ = "topics"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(40), unique=True, nullable=False)  # stored lowercase
    last_fetched_at = db.Column(db.DateTime, nullable=True)

    followers = db.relationship("User", secondary=user_topics, back_populates="topics")
    articles = db.relationship("Article", secondary=article_topics, back_populates="topics")

    def __repr__(self):
        return f"<Topic {self.name}>"


# ---------------------------------------------------------------------------
# Cached news articles and the CVE IDs found in them
# ---------------------------------------------------------------------------

class Article(db.Model):
    __tablename__ = "articles"

    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(1000), unique=True, nullable=False)  # used to skip duplicates
    title = db.Column(db.String(500), nullable=False)
    source_name = db.Column(db.String(200), nullable=True)
    published_at = db.Column(db.DateTime, nullable=True, index=True)
    description = db.Column(db.Text, nullable=True)
    snippet = db.Column(db.String(500), nullable=True)  # short excerpt only, never full text
    provider = db.Column(db.String(20), nullable=False)  # "newsapi" or "gnews"
    fetched_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    topics = db.relationship("Topic", secondary=article_topics, back_populates="articles")
    cves = db.relationship("ArticleCve", back_populates="article", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Article {self.id} {self.title[:40]!r}>"


class ArticleCve(db.Model):
    """One CVE ID mentioned in one article. Whether it is "actively exploited" is
    worked out by joining to kev_entries, so it is never stored here."""

    __tablename__ = "article_cves"

    article_id = db.Column(db.Integer, db.ForeignKey("articles.id"), primary_key=True)
    cve_id = db.Column(db.String(20), primary_key=True, index=True)  # e.g. "CVE-2024-3400"

    article = db.relationship("Article", back_populates="cves")


# ---------------------------------------------------------------------------
# Local copy of CISA's Known Exploited Vulnerabilities (KEV) catalog
# ---------------------------------------------------------------------------

class KevEntry(db.Model):
    __tablename__ = "kev_entries"

    cve_id = db.Column(db.String(20), primary_key=True)
    vendor_project = db.Column(db.String(200))
    product = db.Column(db.String(200))
    vulnerability_name = db.Column(db.String(500))
    date_added = db.Column(db.Date)
    due_date = db.Column(db.Date)
    short_description = db.Column(db.Text)
    required_action = db.Column(db.Text)
    known_ransomware_use = db.Column(db.String(20))  # CISA uses "Known" or "Unknown"
    notes = db.Column(db.Text)  # CISA's references: vendor advisory and patch links
    cwes = db.Column(db.String(200))  # weakness types, comma-separated, e.g. "CWE-77,CWE-78"

    def __repr__(self):
        return f"<KevEntry {self.cve_id}>"


# ---------------------------------------------------------------------------
# User bookmarks (the only thing the MCP server is allowed to write)
# ---------------------------------------------------------------------------

class Bookmark(db.Model):
    __tablename__ = "bookmarks"
    # A user can bookmark a given article only once (saving again updates the note).
    __table_args__ = (db.UniqueConstraint("user_id", "article_id", name="uq_bookmark_user_article"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    article_id = db.Column(db.Integer, db.ForeignKey("articles.id"), nullable=False)
    note = db.Column(db.String(500), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="bookmarks")
    article = db.relationship("Article")

    def __repr__(self):
        return f"<Bookmark user={self.user_id} article={self.article_id}>"


# ---------------------------------------------------------------------------
# Run history for the background jobs
# ---------------------------------------------------------------------------

class SyncLog(db.Model):
    """One row per news fetch or KEV sync, so the app can show when data was
    last updated and so failures can be investigated."""

    __tablename__ = "sync_log"

    id = db.Column(db.Integer, primary_key=True)
    job = db.Column(db.String(20), nullable=False)  # "fetch" or "kev"
    provider = db.Column(db.String(20), nullable=True)  # news provider for "fetch" runs
    ran_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    ok = db.Column(db.Boolean, nullable=False)
    count = db.Column(db.Integer, nullable=False, default=0)
    message = db.Column(db.String(500), nullable=True)
