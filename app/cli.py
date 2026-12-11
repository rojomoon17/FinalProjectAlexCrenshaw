# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Custom `flask ...` commands. More are added later (fetch-news, sync-kev)."""

import click

from app.extensions import db


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create any database tables that don't exist yet. Safe to run again: it
        never changes tables holding your data (users, topics, articles, bookmarks)."""
        from app import models  # noqa: F401  (import so SQLAlchemy knows every table)
        from app.services.kev import kev_table_is_outdated

        # The KEV table gained columns (notes, cwes). It only holds the downloaded
        # catalog, so an old copy is simply dropped and re-created.
        rebuilt_kev = kev_table_is_outdated()
        if rebuilt_kev:
            models.KevEntry.__table__.drop(db.engine)

        db.create_all()
        click.echo("Database tables created (existing ones were left alone).")
        if rebuilt_kev:
            click.echo("The KEV table was rebuilt for new columns. Run `flask sync-kev` to refill it.")

    @app.cli.command("sync-kev")
    def sync_kev_command():
        """Download CISA's Known Exploited Vulnerabilities catalog into the database."""
        from app.services.kev import KevSyncError, sync_kev

        try:
            count = sync_kev()
        except KevSyncError as error:
            # ClickException prints the message and exits with status 1.
            raise click.ClickException(f"KEV sync failed, previous copy kept. {error}")
        click.echo(f"KEV catalog synced: {count} entries.")

    @app.cli.command("clean-article-text")
    def clean_article_text_command():
        """Remove HTML tags from articles stored before fetches started doing it."""
        from app.models import Article
        from app.services.fetchers import strip_html

        def plain(value, max_length):
            return strip_html(value)[:max_length] if value else value  # leave None/"" alone

        changed = 0
        for article in db.session.scalars(db.select(Article)):
            cleaned = {
                "title": plain(article.title, 500),
                "description": plain(article.description, 2000),
                "snippet": plain(article.snippet, 500),
            }
            if any(getattr(article, field) != value for field, value in cleaned.items()):
                for field, value in cleaned.items():
                    setattr(article, field, value)
                changed += 1
        db.session.commit()
        click.echo(f"Cleaned {changed} article(s).")

    @app.cli.command("fetch-news")
    @click.option("--force", is_flag=True, help="Fetch even topics fetched recently.")
    def fetch_news_command(force):
        """Fetch news for every followed topic from the configured provider."""
        from app.services.ingest import run_fetch

        summary = run_fetch(force=force)
        click.echo(
            f"Fetched {len(summary.fetched)} topic(s), skipped {len(summary.skipped)} "
            f"(fetched recently), {summary.new_articles} new article(s)."
        )
        for error in summary.errors:
            click.echo(f"  Error - {error}", err=True)
        if summary.errors:
            raise SystemExit(1)
