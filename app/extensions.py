# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Flask extensions, created here without an app so any module can import them
without circular imports. create_app() connects them to the app."""

from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

# Flask-Login's LoginManager is added in the login step, together with the
# user_loader it requires (it errors on every page without one).

db = SQLAlchemy()
csrf = CSRFProtect()  # CSRF check on every POST/PUT/PATCH/DELETE request
