# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Background jobs: fetch news and refresh the KEV catalog on a schedule.

The scheduler starts on the web server's FIRST REQUEST, not in create_app(),
because create_app() also runs for every `flask` CLI command and for the MCP
server, which must never start background jobs. This also avoids starting
twice under the debug reloader: its file-watching parent process never
handles requests.

Both jobs run every CHECK_MINUTES but only do real work when it's due:
- run_fetch() skips topics fetched within FETCH_MIN_INTERVAL_HOURS, so a newly
  followed topic gets news within the hour while each topic still costs at most
  one API request per interval.
- The KEV job only downloads when the last successful sync is over 24 hours old.
"""

import threading
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

CHECK_MINUTES = 60
FIRST_RUN_DELAY_SECONDS = 10

_scheduler = None
_start_lock = threading.Lock()  # the dev server handles requests on several threads


def fetch_news_job(app):
    from app.services.ingest import run_fetch

    with app.app_context():  # jobs run in a background thread, outside any request
        try:
            summary = run_fetch()
            app.logger.info("Scheduled fetch: %s new article(s), errors: %s",
                            summary.new_articles, summary.errors or "none")
        except Exception:
            app.logger.exception("Scheduled news fetch failed")


def sync_kev_job(app):
    from app.services.kev import kev_is_stale, sync_kev

    with app.app_context():
        try:
            if kev_is_stale():
                app.logger.info("Scheduled KEV sync: %s entries", sync_kev())
        except Exception:
            app.logger.exception("Scheduled KEV sync failed (previous copy kept)")


def start_scheduler(app):
    """Start the background jobs once per process. Does nothing if
    SCHEDULER_ENABLED is false (as in tests)."""
    global _scheduler
    if not app.config.get("SCHEDULER_ENABLED"):
        return None

    with _start_lock:
        if _scheduler is not None:
            return _scheduler

        first_run = datetime.now() + timedelta(seconds=FIRST_RUN_DELAY_SECONDS)
        scheduler = BackgroundScheduler(daemon=True)
        for job in (sync_kev_job, fetch_news_job):  # KEV first, so new articles can be flagged
            scheduler.add_job(
                job, "interval", minutes=CHECK_MINUTES, args=[app], id=job.__name__,
                next_run_time=first_run, max_instances=1, coalesce=True,
            )
            first_run += timedelta(seconds=5)
        scheduler.start()
        _scheduler = scheduler
        app.logger.info("Background scheduler started (checks every %s minutes)", CHECK_MINUTES)
        return scheduler


def init_scheduler(app):
    """Arrange for the scheduler to start on the first web request."""

    @app.before_request
    def _start_scheduler_on_first_request():
        if _scheduler is None:
            start_scheduler(app)
