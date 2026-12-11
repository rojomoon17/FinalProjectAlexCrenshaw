# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for when the background scheduler starts and what its jobs do.
APScheduler itself is replaced with a fake, so no threads are started."""

from datetime import timedelta

import pytest

from app import create_app, scheduler
from app.config import TestConfig
from app.extensions import db
from app.models import SyncLog, utcnow
from app.services import ingest, kev
from app.services.kev import kev_is_stale


class FakeScheduler:
    instances = []

    def __init__(self, **kwargs):
        self.jobs = []
        self.started = False
        FakeScheduler.instances.append(self)

    def add_job(self, func, trigger, **kwargs):
        self.jobs.append(kwargs["id"])

    def start(self):
        self.started = True


@pytest.fixture
def fake_scheduler(monkeypatch):
    FakeScheduler.instances = []
    monkeypatch.setattr(scheduler, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "_scheduler", None)  # restored after each test
    return FakeScheduler


class SchedulerOnConfig(TestConfig):
    SCHEDULER_ENABLED = True


def test_scheduler_not_started_when_disabled(client, fake_scheduler):
    client.get("/")
    assert fake_scheduler.instances == []


def test_scheduler_not_started_by_create_app_alone(fake_scheduler):
    # create_app also runs for CLI commands and the MCP server: no jobs there.
    create_app(SchedulerOnConfig)
    assert fake_scheduler.instances == []


def test_scheduler_starts_once_on_first_request(fake_scheduler):
    app = create_app(SchedulerOnConfig)
    with app.app_context():
        db.create_all()
    client = app.test_client()

    client.get("/")
    client.get("/")

    assert len(fake_scheduler.instances) == 1
    started = fake_scheduler.instances[0]
    assert started.started
    assert started.jobs == ["sync_kev_job", "fetch_news_job"]


def test_fetch_job_survives_errors(app, monkeypatch):
    def broken_run_fetch():
        raise RuntimeError("boom")

    monkeypatch.setattr(ingest, "run_fetch", broken_run_fetch)
    scheduler.fetch_news_job(app)  # must not raise, or the scheduler thread would log it as a crash


def test_kev_job_only_syncs_when_stale(app, monkeypatch):
    calls = []
    monkeypatch.setattr(kev, "sync_kev", lambda: calls.append("sync") or 1)

    scheduler.sync_kev_job(app)  # no sync yet -> stale
    db.session.add(SyncLog(job="kev", ok=True, count=1))
    db.session.commit()
    scheduler.sync_kev_job(app)  # just synced -> skipped

    assert calls == ["sync"]


def _log(ok, hours_ago):
    db.session.add(SyncLog(job="kev", ok=ok, count=0, ran_at=utcnow() - timedelta(hours=hours_ago)))
    db.session.commit()


def test_kev_is_stale(app):
    assert kev_is_stale() is True  # never synced

    _log(ok=False, hours_ago=1)
    assert kev_is_stale() is True  # only a failed sync

    _log(ok=True, hours_ago=30)
    assert kev_is_stale() is True  # last success too old

    _log(ok=True, hours_ago=2)
    assert kev_is_stale() is False
