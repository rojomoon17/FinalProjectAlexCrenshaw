# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Account page: generate or revoke the token the MCP server uses to act for you."""

from flask import Blueprint, flash, make_response, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.services.mcp_tokens import generate_token, revoke_token

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.route("/mcp-token")
@login_required
def mcp_token():
    return render_template("mcp_token.html", new_token=None)


@bp.route("/mcp-token", methods=["POST"])
@login_required
def create_mcp_token():
    token = generate_token(current_user)
    # Show the token in this response only. Not via flash(): Flask's session cookie
    # is signed but NOT encrypted, so the token would be stored readable in the cookie.
    response = make_response(render_template("mcp_token.html", new_token=token))
    response.headers["Cache-Control"] = "no-store"  # don't keep the page in browser cache
    return response


@bp.route("/mcp-token/revoke", methods=["POST"])
@login_required
def revoke_mcp_token():
    revoke_token(current_user)
    flash("MCP token revoked. The MCP server can no longer act for you.", "success")
    return redirect(url_for("account.mcp_token"))
