# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Application factory. `flask run` finds create_app() here automatically."""

import os

from flask import Flask

from app.config import Config
from app.extensions import csrf, db, login_manager


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Fail closed: without a secret key, sessions and CSRF tokens aren't safe.
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")

    # The SQLite database lives in instance/, so make sure that folder exists.
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from app import models  # noqa: F401  (registers the user_loader with Flask-Login)
    from app.routes.auth import bp as auth_bp
    from app.routes.account import bp as account_bp
    from app.routes.articles import bp as articles_bp
    from app.routes.bookmarks import bp as bookmarks_bp
    from app.routes.feed import bp as feed_bp
    from app.routes.main import bp as main_bp
    from app.routes.topics import bp as topics_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(topics_bp)
    app.register_blueprint(feed_bp)
    app.register_blueprint(articles_bp)
    app.register_blueprint(bookmarks_bp)
    app.register_blueprint(account_bp)

    from app.cli import register_cli
    from app.filters import register_filters

    register_cli(app)
    register_filters(app)

    from app.scheduler import init_scheduler

    init_scheduler(app)

    return app
