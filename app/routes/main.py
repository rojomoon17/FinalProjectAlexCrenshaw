# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Public pages."""

from flask import Blueprint, render_template

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    return render_template("index.html")
