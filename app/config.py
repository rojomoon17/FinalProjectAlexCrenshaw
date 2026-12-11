# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""App configuration. Every secret or setting comes from environment variables (.env)."""

import os

from dotenv import load_dotenv

# Load .env explicitly (not just via the `flask` command) so the MCP server,
# which imports the app without the Flask CLI, gets the same settings.
load_dotenv()


def _env_bool(name, default):
    """Read a true/false environment variable."""
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")

    # Session cookie: JavaScript can't read it (HttpOnly is Flask's default) and
    # browsers won't send it on cross-site POSTs (SameSite) — extra CSRF defense.
    SESSION_COOKIE_SAMESITE = "Lax"

    # A relative SQLite path is stored inside Flask's instance/ folder (git-ignored).
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///perception_check.db")

    NEWS_PROVIDER = os.environ.get("NEWS_PROVIDER", "newsapi")
    NEWSAPI_KEY = os.environ.get("NEWSAPI_KEY", "")
    GNEWS_API_KEY = os.environ.get("GNEWS_API_KEY", "")
    FETCH_MIN_INTERVAL_HOURS = int(os.environ.get("FETCH_MIN_INTERVAL_HOURS", "6"))

    SCHEDULER_ENABLED = _env_bool("SCHEDULER_ENABLED", True)

    KEV_FEED_URL = (
        "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
    )


class TestConfig(Config):
    """Used by pytest: in-memory database, no scheduler, no real keys."""

    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SCHEDULER_ENABLED = False
    NEWSAPI_KEY = "test-newsapi-key"
    GNEWS_API_KEY = "test-gnews-key"
