# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""MCP access tokens: how the MCP server knows which user it is acting for.

A user generates a token on the web page and puts it in .env as PC_MCP_TOKEN.
Only the token's SHA-256 hash is stored. SHA-256 (not a slow password hash like
scrypt) is fine here because the token is 32 random bytes: far too many
possibilities to guess, unlike a human-chosen password.
"""

import hashlib
import secrets

from app.extensions import db
from app.models import User


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token(user):
    """Create a new token for `user`, replacing (and so revoking) any old one.
    Returns the plain token: the only time it is ever available."""
    token = secrets.token_urlsafe(32)
    user.mcp_token_hash = hash_token(token)
    db.session.commit()
    return token


def revoke_token(user):
    user.mcp_token_hash = None
    db.session.commit()


def find_user_by_token(token):
    """The user this token belongs to, or None for a missing/unknown token."""
    if not token or not token.strip():
        return None
    return db.session.scalar(db.select(User).filter_by(mcp_token_hash=hash_token(token.strip())))
