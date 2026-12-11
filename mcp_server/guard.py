# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Write guard: the MCP server may only create or update ITS USER's bookmarks.

SQLAlchemy calls before_flush just before sending any INSERT/UPDATE/DELETE to the
database. This listener checks every pending change and refuses the whole flush
if anything other than "this user's Bookmark, added or edited" is in it. Even a
bug in a tool (or a tricked agent) can't change topics, articles, users, or
another user's bookmarks, and can't delete anything.
"""

from sqlalchemy import event

from app.models import Bookmark


class WriteNotAllowed(Exception):
    pass


def install_write_guard(session, user_id):
    """Attach the guard to `session`. Returns a function that removes it again
    (used by the tests; the MCP server keeps it for its whole life)."""

    def check_pending_changes(session, flush_context, instances):
        if session.deleted:
            raise WriteNotAllowed("The MCP server may not delete anything.")
        changed = list(session.new) + [obj for obj in session.dirty if session.is_modified(obj)]
        for obj in changed:
            if not isinstance(obj, Bookmark):
                raise WriteNotAllowed(f"The MCP server may not change {type(obj).__name__} rows.")
            if obj.user_id != user_id:
                raise WriteNotAllowed("The MCP server may only change its own user's bookmarks.")

    event.listen(session, "before_flush", check_pending_changes)
    return lambda: event.remove(session, "before_flush", check_pending_changes)
