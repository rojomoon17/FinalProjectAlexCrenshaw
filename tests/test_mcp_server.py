# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the FastMCP server wiring: the tool list, user binding, startup
checks, and that the write guard survives between tool calls."""

import asyncio
import json

import pytest

from app.extensions import db
from app.models import Topic
from app.services.mcp_tokens import generate_token
from mcp_server import server
from mcp_server.guard import WriteNotAllowed, install_write_guard
from tests.conftest import add_article, follow_topic

EXPECTED_TOOLS = {"get_my_feed", "search_news", "get_article_cves", "check_kev",
                  "get_my_bookmarks", "save_bookmark"}


@pytest.fixture
def alice(app, make_user):
    user = make_user("alice")
    follow_topic(user, "cisco")
    return user


def list_tools(mcp):
    return asyncio.run(mcp.list_tools())


def call(mcp, name, arguments):
    """Call a tool the way a client would; return its JSON result as a dict."""
    result = asyncio.run(mcp.call_tool(name, arguments))
    content = result[0] if isinstance(result, tuple) else result
    return json.loads(content[0].text)


def test_exactly_the_planned_tools(alice):
    assert {tool.name for tool in list_tools(server.build_server(alice.id))} == EXPECTED_TOOLS


def test_no_tool_accepts_a_user_parameter(alice):
    for tool in list_tools(server.build_server(alice.id)):
        properties = set(tool.inputSchema.get("properties", {}))
        assert not {"user_id", "user", "username"} & properties, tool.name


def test_tools_are_bound_to_one_user(alice, make_user):
    bob = make_user("bob")
    follow_topic(bob, "microsoft")
    add_article("https://x/c", "Cisco story", topics=["cisco"])
    add_article("https://x/m", "Microsoft story", topics=["microsoft"])
    # Plain ids, like the real server holds (each tool call ends with a fresh session,
    # which detaches ORM objects loaded before it).
    alice_id, bob_id = alice.id, bob.id

    alice_titles = [a["title"] for a in call(server.build_server(alice_id), "get_my_feed", {})["articles"]]
    bob_titles = [a["title"] for a in call(server.build_server(bob_id), "get_my_feed", {})["articles"]]

    assert alice_titles == ["Cisco story"]
    assert bob_titles == ["Microsoft story"]


def test_tool_errors_are_reported_without_internals(alice):
    with pytest.raises(Exception, match="cve_id must look like"):
        call(server.build_server(alice.id), "check_kev", {"cve_id": "nope"})


def test_resolve_user_requires_valid_token(alice, monkeypatch):
    monkeypatch.delenv("PC_MCP_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        server.resolve_user_id()

    monkeypatch.setenv("PC_MCP_TOKEN", "not-a-real-token")
    with pytest.raises(SystemExit):
        server.resolve_user_id()

    monkeypatch.setenv("PC_MCP_TOKEN", generate_token(alice))
    assert server.resolve_user_id() == alice.id


def test_write_guard_survives_fresh_sessions(alice):
    # The server calls db.session.remove() after every tool call, so the guard
    # must apply to every new session, not just the first one.
    remove = install_write_guard(db.session, alice.id)
    try:
        db.session.remove()
        db.session.add(Topic(name="sneaky"))
        with pytest.raises(WriteNotAllowed):
            db.session.flush()
        db.session.rollback()
    finally:
        remove()
