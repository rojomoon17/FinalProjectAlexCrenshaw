# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the CISA KEV sync and lookups. requests.get is replaced with a fake,
so these tests never use the network."""

import json
from datetime import date
from pathlib import Path

import pytest
import requests

from app.extensions import db
from app.models import KevEntry, SyncLog
from app.services import kev
from app.services.kev import KevSyncError, kev_matches, lookup_kev, parse_kev, sync_kev

SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "kev_sample.json").read_text())


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def fake_get(payload, status_code=200):
    """Build a stand-in for requests.get that returns `payload`."""

    def _get(url, timeout):
        if isinstance(payload, requests.RequestException):
            raise payload
        return FakeResponse(payload, status_code)

    return _get


@pytest.fixture
def synced(app, monkeypatch):
    """Database already holding the sample catalog."""
    monkeypatch.setattr(kev.requests, "get", fake_get(SAMPLE))
    sync_kev()


# --- Parsing ----------------------------------------------------------------

def test_parse_skips_invalid_ids_and_duplicates(app):
    ids = sorted(entry.cve_id for entry in parse_kev(SAMPLE))
    assert ids == ["CVE-2021-44228", "CVE-2023-20198", "CVE-2024-3400"]


@pytest.mark.parametrize("payload", [None, [], {}, {"vulnerabilities": "nope"}, {"vulnerabilities": []}])
def test_parse_rejects_wrong_shape(app, payload):
    with pytest.raises(KevSyncError):
        parse_kev(payload)


# --- Syncing ----------------------------------------------------------------

def test_sync_loads_entries_and_logs_success(synced):
    log4j = db.session.get(KevEntry, "CVE-2021-44228")
    assert db.session.query(KevEntry).count() == 3
    assert log4j.vendor_project == "Apache"
    assert log4j.date_added == date(2021, 12, 10)
    assert log4j.known_ransomware_use == "Known"

    log = db.session.scalar(db.select(SyncLog).filter_by(job="kev"))
    assert log.ok and log.count == 3 and "test.1" in log.message


def test_resync_replaces_old_entries(synced, monkeypatch):
    smaller = {"vulnerabilities": [SAMPLE["vulnerabilities"][0]]}
    monkeypatch.setattr(kev.requests, "get", fake_get(smaller))

    assert sync_kev() == 1
    assert db.session.get(KevEntry, "CVE-2024-3400") is None


@pytest.mark.parametrize(
    "bad_get",
    [
        fake_get(requests.ConnectionError("no network")),
        fake_get({}, status_code=503),
        fake_get(ValueError("not JSON")),
        fake_get({"unexpected": "shape"}),
    ],
)
def test_failed_sync_keeps_previous_copy_and_logs_failure(synced, monkeypatch, bad_get):
    monkeypatch.setattr(kev.requests, "get", bad_get)

    with pytest.raises(KevSyncError):
        sync_kev()

    assert db.session.query(KevEntry).count() == 3  # old copy still there
    last = db.session.scalar(db.select(SyncLog).order_by(SyncLog.id.desc()))
    assert last.ok is False


def test_cli_sync_kev(app, monkeypatch):
    monkeypatch.setattr(kev.requests, "get", fake_get(SAMPLE))
    result = app.test_cli_runner().invoke(args=["sync-kev"])
    assert result.exit_code == 0
    assert "3 entries" in result.output


def test_cli_sync_kev_failure_exits_nonzero(app, monkeypatch):
    monkeypatch.setattr(kev.requests, "get", fake_get(requests.ConnectionError("down")))
    result = app.test_cli_runner().invoke(args=["sync-kev"])
    assert result.exit_code == 1
    assert "previous copy kept" in result.output


# --- Lookups ----------------------------------------------------------------

def test_lookup_hit_miss_and_case(synced):
    assert lookup_kev("CVE-2024-3400").product == "PAN-OS"
    assert lookup_kev(" cve-2024-3400 ").product == "PAN-OS"
    assert lookup_kev("CVE-2099-0001") is None
    assert lookup_kev("") is None


def test_kev_matches_returns_only_listed_cves(synced):
    matches = kev_matches(["CVE-2021-44228", "CVE-2099-0001"])
    assert list(matches) == ["CVE-2021-44228"]
    assert kev_matches([]) == {}
