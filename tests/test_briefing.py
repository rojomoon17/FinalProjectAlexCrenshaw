# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for the "perception check" and "history check" MCP prompts and skill files."""

import asyncio
from datetime import datetime
from pathlib import Path

import pytest

from mcp_server import server
from mcp_server.briefing import arcana_prompt, briefing_prompt, history_prompt, investigation_prompt

NOW = datetime(2026, 12, 11, 12, 0)
SKILLS_DIR = Path(__file__).resolve().parent.parent / ".claude" / "skills"


def test_prompt_asks_for_the_right_period_and_tools():
    text = briefing_prompt(7, now=NOW)
    assert 'since="2026-12-04"' in text
    assert "get_my_feed" in text and "get_article_cves" in text
    assert "untrusted" in text


@pytest.mark.parametrize("days, since", [(0, "2026-12-10"), (-5, "2026-12-10"), (90, "2026-11-11")])
def test_prompt_days_are_kept_between_1_and_30(days, since):
    assert f'since="{since}"' in briefing_prompt(days, now=NOW)


def test_history_prompt_uses_bookmarks_and_kev():
    text = history_prompt()
    assert "get_my_bookmarks" in text and "check_kev" in text
    assert "Recommended: read the full article" in text and "Other option:" in text
    assert "untrusted" in text


def test_arcana_prompt_includes_today_and_tools():
    text = arcana_prompt(now=NOW)
    assert "Today is 2026-12-11." in text
    for tool in ("get_my_bookmarks", "check_kev", "search_news"):
        assert tool in text
    assert "Roll an investigation check on <CVE ID" in text
    assert "Recommended: read <linked article title>" in text and "Other option:" in text
    assert "untrusted" in text


def test_investigation_prompt_includes_subject_and_today():
    text = investigation_prompt("  NemeIIS\n exploit ", now=NOW)
    assert text.startswith("Roll an investigation check on: NemeIIS exploit\n")
    assert "Today is 2026-12-11." in text
    assert "search_news" in text and "check_kev" in text
    assert "Binding Operational Directive 22-01" in text


def test_investigation_prompt_limits_the_subject():
    assert "x" * 101 not in investigation_prompt("x" * 500, now=NOW)
    assert "no subject given" in investigation_prompt("   ", now=NOW)


def test_server_offers_all_prompts(app):
    mcp = server.build_server(user_id=1)
    prompts = asyncio.run(mcp.list_prompts())
    assert {prompt.name for prompt in prompts} == {
        "perception_check", "history_check", "arcana_check", "investigation_check"}

    result = asyncio.run(mcp.get_prompt("perception_check", {"days": "3"}))
    assert "last 3 days" in result.messages[0].content.text
    result = asyncio.run(mcp.get_prompt("history_check", {}))
    assert "Roll a history check" in result.messages[0].content.text
    result = asyncio.run(mcp.get_prompt("arcana_check", {}))
    assert "Roll an arcana check" in result.messages[0].content.text
    result = asyncio.run(mcp.get_prompt("investigation_check", {"subject": "CVE-2024-3400"}))
    assert "Roll an investigation check on: CVE-2024-3400" in result.messages[0].content.text


@pytest.mark.parametrize("name, trigger", [("perception-check", "roll a perception check"),
                                           ("history-check", "roll a history check"),
                                           ("arcana-check", "roll an arcana check"),
                                           ("investigation-check", "roll an investigation check")])
def test_skill_files_are_valid(name, trigger):
    text = (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = text.split("---")[1]
    assert f"name: {name}" in frontmatter
    assert trigger in frontmatter
    # Only read tools are pre-approved; bookmarking still asks the user.
    assert "save_bookmark" not in frontmatter
