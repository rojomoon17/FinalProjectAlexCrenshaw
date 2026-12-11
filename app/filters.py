# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Jinja template filters, e.g. {{ article.published_at|time_ago }}."""

from app.models import utcnow


def time_ago(value, now=None):
    """A short relative time like "3h ago" for a UTC datetime (or "" if None).
    Anything older than 30 days is shown as a date instead."""
    if value is None:
        return ""
    seconds = int(((now or utcnow()) - value).total_seconds())
    if seconds < 60:
        return "just now"  # also covers small clock differences into the future
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}m ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    if days < 30:
        return f"{days}d ago"
    return value.strftime("%Y-%m-%d")


def utc_timestamp(value):
    """Full timestamp for tooltips: "2026-12-10 09:44 UTC"."""
    return value.strftime("%Y-%m-%d %H:%M UTC") if value else ""


def register_filters(app):
    app.add_template_filter(time_ago, "time_ago")
    app.add_template_filter(utc_timestamp, "utc")
