# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Custom `flask ...` commands. More are added later (fetch-news, sync-kev)."""

import click

from app.extensions import db


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create any database tables that don't exist yet. Safe to run again:
        it never deletes or changes existing tables or data."""
        from app import models  # noqa: F401  (import so SQLAlchemy knows every table)

        db.create_all()
        click.echo("Database tables created (existing ones were left alone).")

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
