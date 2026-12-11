# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Flask extensions, created here without an app so any module can import them
without circular imports. create_app() connects them to the app."""

from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
csrf = CSRFProtect()

# The user_loader that Flask-Login requires is defined in models.py, next to User.
login_manager = LoginManager()
login_manager.login_view = "auth.login"  # where @login_required sends logged-out users
login_manager.login_message_category = "error"  # CSRF check on every POST/PUT/PATCH/DELETE request
