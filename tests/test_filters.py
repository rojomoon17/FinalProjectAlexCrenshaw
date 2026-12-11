# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the Jinja template filters."""

from datetime import datetime, timedelta

import pytest

from app.filters import time_ago, utc_timestamp

NOW = datetime(2026, 12, 11, 12, 0)


@pytest.mark.parametrize(
    "age, expected",
    [
        (timedelta(seconds=20), "just now"),
        (timedelta(seconds=-30), "just now"),  # slightly in the future (clock skew)
        (timedelta(minutes=5), "5m ago"),
        (timedelta(hours=3, minutes=59), "3h ago"),
        (timedelta(days=2, hours=5), "2d ago"),
        (timedelta(days=45), "2026-10-27"),
    ],
)
def test_time_ago(age, expected):
    assert time_ago(NOW - age, now=NOW) == expected


def test_time_ago_and_utc_handle_missing_values():
    assert time_ago(None) == ""
    assert utc_timestamp(None) == ""


def test_utc_timestamp():
    assert utc_timestamp(datetime(2026, 12, 10, 9, 44, 30)) == "2026-12-10 09:44 UTC"
