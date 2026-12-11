# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the "perception check" briefing: the MCP prompt and the skill file."""

import asyncio
from datetime import datetime
from pathlib import Path

import pytest

from mcp_server import server
from mcp_server.briefing import briefing_prompt

NOW = datetime(2026, 12, 11, 12, 0)
SKILL_FILE = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "perception-check" / "SKILL.md"


def test_prompt_asks_for_the_right_period_and_tools():
    text = briefing_prompt(7, now=NOW)
    assert 'since="2026-12-04"' in text
    assert "get_my_feed" in text and "get_article_cves" in text
    assert "untrusted" in text


@pytest.mark.parametrize("days, since", [(0, "2026-12-10"), (-5, "2026-12-10"), (90, "2026-11-11")])
def test_prompt_days_are_kept_between_1_and_30(days, since):
    assert f'since="{since}"' in briefing_prompt(days, now=NOW)


def test_server_offers_the_prompt(app):
    mcp = server.build_server(user_id=1)
    prompts = asyncio.run(mcp.list_prompts())
    assert [prompt.name for prompt in prompts] == ["perception_check"]

    result = asyncio.run(mcp.get_prompt("perception_check", {"days": "3"}))
    assert "last 3 days" in result.messages[0].content.text


def test_skill_file_is_valid():
    text = SKILL_FILE.read_text(encoding="utf-8")
    frontmatter = text.split("---")[1]
    assert "name: perception-check" in frontmatter
    assert "roll a perception check" in frontmatter
    # Only read tools are pre-approved; bookmarking still asks the user.
    assert "save_bookmark" not in frontmatter
