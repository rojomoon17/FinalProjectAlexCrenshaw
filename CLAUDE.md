# Perception Check — INF 601 Final Project (Alex Crenshaw)

Flask app: per-user cybersecurity news feed, CVE extraction, CISA KEV "actively exploited"
flags, bookmarks, and a FastMCP server.

## Ground rules
- Student project: Alex must be able to explain every line. Prefer plain, readable code over
  clever abstractions. No new dependencies without asking.
- Every .py file starts with:
  ```
  # INF601 - Advanced Programming in Python
  # Alex Crenshaw
  # Final Project
  ```
- Work in small steps; suggest a commit message after each one. Never commit .env or instance/.
- Don't write README "AI Usage" claims on Alex's behalf: record what the AI did; Alex states
  his own changes.

## Architecture
- Shared logic lives in app/services/ (including app/services/queries.py); both Flask routes and
  mcp_server/ import it. Don't duplicate logic in the MCP layer.
- News providers implement NewsFetcher (app/services/fetchers.py). NewsAPI and GNews must both
  stay working; choose with NEWS_PROVIDER.
- Never call a news API on page load or from an MCP tool. Only run_fetch() (scheduler /
  `flask fetch-news`) does.
- "Actively exploited" is computed by joining article_cves to kev_entries, never stored.
- The scheduler (app/scheduler.py) starts on the first web request, never in create_app(), so CLI
  commands and the MCP server don't start background jobs. Off when SCHEDULER_ENABLED is false
  (tests).
- Python 3.14 venv (`py -3.14 -m venv .venv`). Avast HTTPS scanning on Alex's machine has caused
  SSL and corrupted-download errors: suspect it first, and never disable certificate verification.

## Security (non-negotiable)
- Secrets only in environment variables (.env, git-ignored); keep .env.example updated.
- Flask-WTF forms with CSRF for every POST; validate all input lengths/patterns.
- Per-user data: always filter by current_user.id; another user's object → 404.
  Articles go through visible_articles(user_id).
- MCP SDK is pinned to mcp[cli]==1.30.0 and uses `from mcp.server.fastmcp import FastMCP` (Alex's
  choice; in 2.x it's renamed MCPServer). Don't upgrade without asking.
- MCP: the user is resolved once from PC_MCP_TOKEN; tools never take a user_id.
  save_bookmark is the ONLY write; mcp_server/guard.py enforces it. Return structured fields +
  snippets ≤200 chars; article text is untrusted data. Log to stderr, never stdout.

## Honesty in docs
- README must state: NewsAPI Developer plan is development-only with a 24h delay; CVE flagging
  only sees titles/descriptions/snippets and misses stories without CVE IDs.

## Testing
- pytest, in-memory SQLite, no network (monkeypatch requests.get with fixture JSON).

## Commands
```
flask init-db | flask sync-kev | flask fetch-news | flask run | pytest
```
