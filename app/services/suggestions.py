# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Topic suggestions for the Topics page.

Two lists:
- STARTER_TOPICS: a short, hand-picked list shown as one-click buttons for new users.
- topic_suggestions(): the type-ahead list for the "add topic" field. It combines
  hand-picked security terms with the vendors that appear most often in CISA's KEV
  catalog (the vendors with the most actively exploited vulnerabilities), so it
  stays relevant as the catalog changes.

Suggestions never include topics that other users follow: that would reveal what
other people are interested in.
"""

import re

from app.extensions import db
from app.forms import TOPIC_MAX_LENGTH, TOPIC_MIN_LENGTH, TOPIC_PATTERN, clean_topic
from app.models import KevEntry

# Shown as buttons to help new users get started.
STARTER_TOPICS = [
    "ransomware",
    "zero-day",
    "phishing",
    "data breach",
    "supply chain",
    "microsoft",
    "cisco",
    "fortinet",
    "ivanti",
    "palo alto networks",
]

# Extra security terms for the type-ahead list (vendors come from the KEV catalog).
COMMON_TOPICS = STARTER_TOPICS + [
    "malware",
    "botnet",
    "spyware",
    "infostealer",
    "ddos",
    "exploit",
    "vulnerability",
    "patch tuesday",
    "critical infrastructure",
    "healthcare",
    "cloud security",
    "aws",
    "azure",
    "okta",
    "crowdstrike",
    "openssl",
    "chrome",
    "windows",
    "ios",
]

KEV_VENDOR_LIMIT = 50  # how many of the most-listed KEV vendors to suggest

_VALID_TOPIC = re.compile(TOPIC_PATTERN)


def is_valid_topic(name):
    """True if `name` could be followed as-is (same rules as TopicForm)."""
    return bool(name) and TOPIC_MIN_LENGTH <= len(name) <= TOPIC_MAX_LENGTH and bool(
        _VALID_TOPIC.match(name)
    )


def top_kev_vendors(limit=KEV_VENDOR_LIMIT):
    """Vendor names with the most entries in the KEV catalog, cleaned up like topics.
    Names that aren't valid topic names (e.g. with brackets) are left out."""
    rows = db.session.execute(
        db.select(KevEntry.vendor_project)
        .where(KevEntry.vendor_project.is_not(None))
        .group_by(KevEntry.vendor_project)
        .order_by(db.func.count().desc(), KevEntry.vendor_project)
        .limit(limit)
    )
    names = (clean_topic(vendor) for (vendor,) in rows)
    return [name for name in names if is_valid_topic(name)]


def topic_suggestions(exclude=()):
    """Sorted, de-duplicated suggestions for the type-ahead list, minus `exclude`
    (the topics the user already follows)."""
    followed = set(exclude)
    names = {clean_topic(name) for name in COMMON_TOPICS} | set(top_kev_vendors())
    return sorted(name for name in names if is_valid_topic(name) and name not in followed)


def starter_topics(exclude=()):
    """The starter buttons, minus topics the user already follows."""
    followed = set(exclude)
    return [name for name in STARTER_TOPICS if name not in followed]
