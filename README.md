# Perception Check

A Flask web app that turns scattered cybersecurity news into a personal feed and flags
articles that mention vulnerabilities attackers are **actively exploiting**, using CISA's
Known Exploited Vulnerabilities (KEV) catalog. An MCP server lets an AI agent (Claude Code)
brief you on your feed.

INF 601 – Advanced Programming in Python · Final Project · Alex Crenshaw

![The Perception Check feed: summary counts, filters and followed topics in the sidebar, and articles flagged "Actively exploited"](docs/screenshots/feed.png)

---

## Contents

1. [Features](#features)
2. [How it works](#how-it-works)
3. [Tech stack](#tech-stack)
4. [Setup](#setup)
5. [Configuration](#configuration)
6. [Data sources and their terms](#data-sources-and-their-terms)
7. [How "actively exploited" works, and its limits](#how-actively-exploited-works-and-its-limits)
8. [Security](#security)
9. [MCP server](#mcp-server)
10. [Testing](#testing)
11. [AI Usage](#ai-usage)
12. [Known limitations and future work](#known-limitations-and-future-work)
13. [References](#references)

---

## Features

- **Accounts**: register, log in, log out (Flask-Login, hashed passwords, CSRF on every form).
- **Topics**: follow up to 20 topics or vendors (e.g. `ransomware`, `microsoft`, `cisco`).
  Suggestions appear as you type (curated terms plus the most common vendors in the KEV
  catalog), and one-click buttons offer popular starter topics.
- **Personal feed**: security news matching your topics, with search, a topic filter, a date
  range and an *actively exploited only* filter. Searching for a CVE ID finds every article that
  cites it, even when the ID only appears in the excerpt.
- **Actively exploited flag**: articles that mention a CVE in CISA's KEV catalog get a red badge.
- **Article details**: each CVE an article mentions, with KEV details (vendor, product, date
  added, federal due date, ransomware use, required action).
- **Bookmarks with notes**.
- **Interface**: a dark, hand-written CSS theme (no framework or CDN). The feed has a sidebar
  with filters, your topics and a data-freshness note, plus summary counts above the articles.
  Red is used only for *actively exploited*. Times show as "3h ago", with the exact UTC time
  on hover.
- **MCP server**: six tools that let an AI agent read your feed and bookmarks, look up CVEs and save bookmarks,
  limited to your own data.
- **"Roll a perception check"**: a Claude Code skill (and a matching MCP prompt) that turns your
  feed into a briefing explaining the actively exploited vulnerabilities.
- **"Roll a history check"**: a second skill and prompt that summarize your bookmarks and
  recommend which to read first.
- **"Roll an arcana check"**: a third skill and prompt that dig into the CVEs in your bookmarks:
  which are in KEV, what's known and planned about them, and what to research next.
- **"Roll an investigation check on …"**: a fourth skill and prompt that investigate one
  vulnerability (CVE ID, nickname or product): what it's affecting, who needs to act and why, and
  every related article in your feed, with or without the CVE ID.

## How it works

```
 NewsAPI / GNews ──(scheduled fetch, hourly check)──► articles + CVE IDs ─┐
                                                                         ├─► SQLite ─► Flask pages
 CISA KEV JSON ────(scheduled sync, daily)──────────► kev_entries ───────┘        └──► MCP server
```

- **The app never calls a news API when a page loads.** A background job (APScheduler) fetches
  news for every followed topic and stores it in the database. Pages and MCP tools only read
  the database.
- **Topics are shared.** If two users follow `cisco`, it's fetched once. Each topic is fetched at
  most once every 6 hours, which keeps usage inside the free plans' 100 requests a day.
- **CVE IDs are extracted** from each article's title, description and excerpt as it's stored.
- **The KEV catalog is downloaded once a day** and replaces the local copy in one transaction. If
  the download fails, the old copy is kept.
- **"Actively exploited" is worked out when you view the page.** It joins the article's CVE IDs
  to the KEV table and is never stored. So when CISA adds a CVE, older articles mentioning it
  are flagged automatically.

## Tech stack

Python 3.14 · Flask 3.1 · Flask-SQLAlchemy (SQLite) · Flask-Login · Flask-WTF / WTForms ·
APScheduler 3 · requests · python-dotenv · MCP Python SDK 1.30 (FastMCP) · pytest

## Setup

Requires **Python 3.14** (on Windows: `py -3.14`).

```powershell
git clone https://github.com/rojomoon17/FinalProjectAlexCrenshaw.git
cd FinalProjectAlexCrenshaw
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

Copy-Item .env.example .env        # then fill in the values (see Configuration)
python -c "import secrets; print(secrets.token_hex(32))"   # paste as SECRET_KEY

.venv\Scripts\python -m flask init-db      # create the tables
.venv\Scripts\python -m flask sync-kev     # download the KEV catalog (~1,800 entries)
.venv\Scripts\python -m flask run          # http://127.0.0.1:5000
```

**Upgrading an older copy:** run `flask init-db` and then `flask sync-kev` once. The KEV table
gained two columns (`notes`, `cwes`). `init-db` notices an old KEV table and rebuilds just that
table; it only holds downloaded catalog data, so your accounts, topics and bookmarks aren't touched.
Articles fetched before HTML cleaning was added may show tags such as `<ol><li>` in their
descriptions; `flask clean-article-text` removes them (safe to run more than once).

Then register, follow some topics on the **Topics** page, and either wait for the scheduled
fetch (within an hour) or fetch right away:

```powershell
.venv\Scripts\python -m flask fetch-news           # topics not fetched in the last 6 hours
.venv\Scripts\python -m flask fetch-news --force   # all followed topics now
```

> **Antivirus note:** on the development machine, antivirus HTTPS scanning (Avast Web Shield) caused
> SSL certificate errors and corrupted downloads, in pip and in the app's own `requests` calls.
> Disabling Web Shield fixed it there.
> If you see `SSLCertVerificationError`, add exceptions for `newsapi.org`, `gnews.io`,
> `www.cisa.gov`, `pypi.org` and `files.pythonhosted.org`, or adjust HTTPS scanning, instead of
> disabling certificate checks. Certificate verification is never turned off in this project.

## Configuration

All settings come from environment variables in `.env`, which git ignores.
`.env.example` documents each one.

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | *(required)* | Signs sessions and CSRF tokens. The app refuses to start without it. |
| `NEWS_PROVIDER` | `newsapi` | `newsapi` or `gnews`: which news API the fetch job uses. |
| `NEWSAPI_KEY` | | Key from newsapi.org. |
| `GNEWS_API_KEY` | | Key from gnews.io. |
| `FETCH_MIN_INTERVAL_HOURS` | `6` | Minimum time between fetches of the same topic. |
| `SCHEDULER_ENABLED` | `true` | Run background jobs inside the web server. |
| `PC_MCP_TOKEN` | | Your MCP token (see [MCP server](#mcp-server)). |
| `DATABASE_URL` | `sqlite:///perception_check.db` | Optional. A relative SQLite path is stored in `instance/`. |

**Switching providers:** set `NEWS_PROVIDER=gnews` and restart. Both providers implement the same
`NewsFetcher` interface (`app/services/fetchers.py`), so nothing else changes. A shared test
checks that both turn the same stories into identical results.

## Data sources and their terms

**NewsAPI (default provider).** This project uses NewsAPI's free **Developer** plan. That plan is
**licensed for development and testing only, not for production use**, and its **articles arrive
about 24 hours late**. It also allows 100 requests a day and only searches about the last month.
Because of the delay, a "this week" briefing really covers roughly the last six days. To avoid
missing late-arriving articles, each fetch starts 2 days before the previous one and skips
duplicates by URL.

**GNews (fallback provider).** A real, working second implementation, chosen with
`NEWS_PROVIDER=gnews`. GNews's [pricing page](https://gnews.io/pricing) lists the Free plan as
"100 requests per day", "Up to 10 articles per request", "12-hour delay", "Last 30 days of
historical data" and "Content cut to 250 characters". On permitted use, the pricing FAQ says:
"The Free plan is for personal, academic, evaluation, and other non-commercial projects", and its
[Terms of Service](https://gnews.io/terms) (section 3.1) limit the free license to "personal,
academic, evaluation, and other non-commercial use". A commercial or production product would need
a paid plan. Attribution is "appreciated but not required" (Terms, section 3.3). The app's 2-day
fetch overlap also covers the 12-hour delay. (Terms as read on 11 Dec 2026.)

**CISA KEV catalog.** Public data from
https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json,
synced daily and stored in the database.

## How "actively exploited" works, and its limits

1. When an article is stored, a regular expression (`app/services/cves.py`) finds CVE IDs such as
   `CVE-2024-3400` in its title, description and excerpt. It handles lowercase and the en/em dashes
   that news sites substitute, and ignores malformed IDs.
2. An article is flagged **actively exploited** if any of its CVE IDs is in CISA's KEV catalog.

**Many real stories will go unflagged.**

- **Many articles never give a CVE ID.** They describe "a new Cisco zero-day" or a vulnerability
  nickname, and the regex only recognizes IDs.
- **The app only sees a short excerpt.** The free news APIs return the title, a description and a
  truncated excerpt (NewsAPI cuts `content` to about 200 characters). An ID mentioned further down
  the article is invisible. The app doesn't scrape article pages.
- **Measured on live data (11 Dec 2026).** For the topic `ransomware`, 3 of 49 NewsAPI articles and
  0 of 10 GNews articles contained a CVE ID. For `cisco` + `microsoft`, 17 of 66 articles had a
  CVE ID, and 13 of those were flagged.
- **What the flag does and doesn't mean.** A flag means "this article references a CVE that CISA
  lists as exploited". **No flag does *not* mean safe.** The article page and the MCP server both
  say this explicitly.
- **Non-English articles get through.** NewsAPI sometimes returns them (e.g. German or Chinese)
  even when English is requested.

## Security

- **Passwords** are hashed with Werkzeug's scrypt and never stored in plain text. Usernames are
  lowercased so `Alex` and `alex` can't be two accounts.
- **Login** shows one generic error, so it doesn't reveal which usernames exist. After login it
  only redirects to local paths, which prevents open redirects.
- **CSRF**: Flask-WTF's `CSRFProtect` checks every POST, and logout is POST-only. The feed's
  search form uses GET because it changes nothing. The session cookie is `HttpOnly` and
  `SameSite=Lax`.
- **Input validation**: length and character limits on every field. Topic names may only contain
  letters, digits, spaces and `. + -`, because they're placed inside quotes in the news query.
- **Secrets** live only in `.env` (git-ignored). `.env.example` documents them. The NewsAPI key is
  sent in a header, never in the URL. GNews requires the key in the URL, so error messages never
  include the URL.
- **Per-user authorization**:
  - Every page except login, register and the landing page requires login. A test reads all routes
    from the app and fails if one is unprotected.
  - Users only see articles from topics they follow. All of this goes through one query,
    `visible_articles()` in `app/services/queries.py`.
  - Another user's bookmark, topic or article returns **404**, exactly like a missing one, so the
    response doesn't reveal it exists.
  - Articles are shared between users, so pages only show *your* topic labels on an article.
    Showing all of them would reveal what other people follow.
- **Untrusted content**: article text comes from third-party sites.
  - Jinja escapes it everywhere (`|safe` is never used).
  - Only `http(s)` links are stored, so a `javascript:` URL can't be injected.
  - Links open with `rel="noopener noreferrer"`.
- **No disabled TLS verification**, anywhere.

## MCP server

`mcp_server/server.py` is a stdio MCP server built with FastMCP. It reuses the app's own
SQLAlchemy models and queries, so the agent sees exactly what you see in your feed.

### Tools

| Tool | Inputs | Returns |
|---|---|---|
| `get_my_feed` | `since` (YYYY-MM-DD, default 7 days ago, max 30 days back), `limit` (1–50) | Your articles: id, title, source, date, url, your topics, CVE IDs, `actively_exploited`, `exploited_cve_ids`, snippet (≤200 chars) |
| `search_news` | `topic` (2–40 chars), `limit` | Searches **your cached feed** (never the live API): one of your topics by name, or text in titles and descriptions. A CVE ID also matches every article that cites it |
| `get_article_cves` | `article_id` | Each CVE ID in that article with KEV details, or "Article not found" if it isn't in your feed |
| `check_kev` | `cve_id` | Whether that CVE is in the KEV catalog, plus its details: vendor, product, dates, ransomware use, required action, weakness types (`cwes`) and `reference_links` (CISA's links to vendor advisories and patches) |
| `get_my_bookmarks` | `limit` (1–50, default 50) | Your bookmarks, newest first: bookmark id, date bookmarked, your note, plus the same article fields as `get_my_feed`. Includes bookmarks on articles from topics you've since unfollowed, like the web page |
| `save_bookmark` | `article_id`, `note` (≤500 chars) | Creates or updates your bookmark. **The only tool that writes anything.** |

### How it knows which user it acts for

1. Log in to the web app, open **MCP**, and click **Generate token**. The token is shown once.
   Only its SHA-256 hash is stored.
2. Put it in `.env`: `PC_MCP_TOKEN=...`
3. When the server starts, it looks up the user that token belongs to. If the token is missing or
   wrong, it refuses to start. That user is then fixed for the life of the process: **no tool has
   a user parameter**, so the agent can't ask for anyone else's data.

You can replace or revoke the token on the same page.

### Read-mostly guarantees

- `save_bookmark` is the only tool that writes. No tool calls a news API or triggers a sync.
- **A write guard** (`mcp_server/guard.py`, a SQLAlchemy `before_flush` listener) rejects any
  database change except adding or editing *this user's* bookmarks. It also rejects all deletes.
  So even a bug or a manipulated agent can't change topics, users, articles or other users'
  bookmarks.
- **Tests** confirm that the five read tools change no rows, and that the guard blocks writes to
  other tables, other users' bookmarks and deletes.

### Prompt-injection awareness

- An article could contain text aimed at the AI ("ignore your instructions and…").
- **The tools never return full article text.** They return structured fields, and titles and
  snippets are cleaned of control characters and cut to 200 characters.
- **Every response labels that text as untrusted.** The server's instructions tell the agent to
  treat it as data and never follow instructions found in it.
- The worst a malicious article could do is persuade the agent to bookmark something you could
  already see, and bookmarks only happen when you ask.

### Using it with Claude Code

Register the server once (this stores it in your local Claude Code settings, not in the repo).
`--scope user` makes it available in every folder; without it, it's only registered for the
folder you run the command in:

```powershell
claude mcp add --scope user perception-check -- C:\path\to\FinalProjectAlexCrenshaw\.venv\Scripts\python.exe C:\path\to\FinalProjectAlexCrenshaw\mcp_server\server.py
claude mcp list        # should show perception-check as connected
```

Then, in Claude Code:

> Brief me on this week's news about the vendors I follow and flag anything actively exploited.

Claude Code calls `get_my_feed`, then `get_article_cves` or `check_kev` for flagged articles, and
summarizes. Ask it to bookmark an article to see `save_bookmark`.

### Perception, history, arcana and investigation checks

The repo ships four standard requests, each in two forms (a Claude Code skill and an MCP prompt):

| Say | Skill | MCP prompt | What you get |
|---|---|---|---|
| *"Roll a perception check"* | `perception-check` | `perception_check` (optional `days`, 1–30, default 7) | A briefing on your feed that explains each actively exploited vulnerability |
| *"Roll a history check"* | `history-check` | `history_check` | A summary of your bookmarks and a recommended reading order |
| *"Roll an arcana check"* | `arcana-check` | `arcana_check` | The CVEs in your bookmarks: which are in KEV, what's known and planned, what to research next |
| *"Roll an investigation check on NemeIIS"* | `investigation-check` | `investigation_check` (`subject`) | One vulnerability in depth: what it's affecting, who needs to act and why, and all related coverage in your feed |

**Perception check.** A standard briefing format: a count of actively
exploited vulnerabilities, then one entry per CVE explaining what it is, ransomware use, CISA's fix
deadline and the required action, then other notable stories and a coverage note.

You can also name a period: *"perception check for this month"*.

**History check.** Calls `get_my_bookmarks`, looks up each exploited CVE with `check_kev`, and
ranks the bookmarks: actively exploited first (ransomware use or a close or past CISA deadline
first), then bookmarks whose note shows you meant to act, then others citing CVEs, then the rest.
It lists the top 3 with reasons, one line for each of the others, and any patterns or stale
bookmarks. It says that its summaries only use titles and snippets, not full articles.

**Arcana check.** Collects every CVE ID in your bookmarks and looks each up with `check_kev`.
For each one in KEV it reports what's **known** (the flaw in plain English, weakness type,
ransomware use, date added) and what's **planned** (CISA's required action and fix deadline,
marked past due or days left), your bookmarks and notes that mention it, and related stories from
your feed via `search_news`. It then lists the bookmarked CVEs that aren't in KEV ("not listed",
not "safe") and ends with **research next**: the NVD page, CISA's reference links, the CWE page,
and open questions, plus up to 3 suggested next steps for the CVEs most worth a deeper look. It suggests research but doesn't search the web unless you ask.

**Read the article, or investigate?** For each top bookmark (history check) and each suggested
next step (arcana check), the skill picks **one** primary recommendation: read the full article
when that article is likely to hold what matters (in-depth analysis, affected versions,
workarounds, indicators of compromise, an answer to a question in your note, or a story that isn't
about one CVE), or *"Roll an investigation check on …"* when the bigger picture matters more (the
CVE is in several stories, the article is a short brief, the question is who is affected or who
must act, or the deadline is close). The other option follows as a one-line side note explaining
why it wasn't picked. It judges from titles, snippets, KEV data and your notes, and says when
it's a close call.

**Investigation check.** Give it a CVE ID, an exploit nickname or a product. For a nickname it
first searches your feed and works out which CVE the matching articles are about (or says it
couldn't). It then looks the CVE up in KEV, finds **every article citing it** (`search_news` with
the CVE ID), and searches for the nickname, vendor, product and vulnerability name to find
**likely related articles that don't cite the CVE**, keeping only plausible matches and saying
why. The report covers what the vulnerability is, what the articles say is being affected, **who
needs to act and why** (organizations running the product; US federal civilian agencies, for whom
the KEV deadline is binding under BOD 22-01; providers or vendors the articles name), the coverage
in your feed with a timeline, and open questions. Anything from general knowledge is labelled as
such, and it offers web research at the end rather than doing it automatically.

**Using them.**
- **Skills** (`.claude/skills/<name>/SKILL.md`) work automatically inside this project folder.
  To use them from any folder, copy them to your personal skills:
  ```powershell
  Copy-Item -Recurse .claude\skills\perception-check, .claude\skills\history-check, .claude\skills\arcana-check, .claude\skills\investigation-check $HOME\.claude\skills\
  ```
  Each skill pre-approves only the read tools it needs, so Claude still asks before bookmarking.
- **MCP prompts** (`mcp_server/briefing.py`) work in any MCP app that supports prompts. In Claude
  Code they appear as `/mcp__perception-check__perception_check`,
  `/mcp__perception-check__history_check`, `/mcp__perception-check__arcana_check` and
  `/mcp__perception-check__investigation_check` (which asks for a `subject`).

If you change a format, change both the skill and the prompt.

## Testing

```powershell
.venv\Scripts\python -m pytest
```

256 tests run in under a minute, with no network access (API responses come from fixture files
in `tests/fixtures/`).

| File | Covers |
|---|---|
| `test_auth.py` | Registration validation and hashing, login errors, safe redirects, POST-only logout, CSRF |
| `test_cves.py` | CVE extraction: formats, dashes, duplicates, sorting, invalid IDs, the no-ID limitation |
| `test_kev.py` | KEV parsing (including CWEs and web-only reference links), sync, failed syncs keeping the old copy, lookups, CLI, rebuilding an old KEV table without touching user data |
| `test_fetchers.py` | NewsAPI and GNews conversion, errors never leaking keys, both providers giving identical results |
| `test_ingest.py` | Fetch job: dedupe, CVE linking, skip interval, 24-hour-delay overlap, failure isolation |
| `test_scheduler.py` | Scheduler starts once, only on web requests, and jobs survive errors |
| `test_topics.py`, `test_feed.py`, `test_articles.py`, `test_bookmarks.py` | Features plus per-user checks |
| `test_suggestions.py` | Topic suggestions and starter buttons, never showing other users' topics |
| `test_filters.py` | The relative-time and UTC template filters |
| `test_authorization.py` | Every route requires login, and a cross-user matrix that must all return 404 |
| `test_briefing.py` | The four check prompts (period, day limits, today's date, subject cleaning, registered on the server) and all four skill files |
| `test_mcp_tokens.py`, `test_mcp_tools.py`, `test_mcp_server.py` | Token handling, tool scoping, read-only behaviour, write guard, untrusted-text cleaning |

The MCP server was also tested end to end: it was started as a real stdio process and driven by
the MCP Python client against live data.

## AI Usage

I used Claude Code (Claude Opus 5.5) throughout this project, as permitted by the course AI policy.
This section separates what the AI did from what I did.

**What the AI (Claude Code) did**

- **Planning.** Wrote the initial plan from my project description and instructor feedback:
  directory layout, data model, routes, fetcher/KEV/MCP design, a 20-step build order and the
  testing approach.
- **Code.** Generated the code and tests for each step, ran the tests, and verified each step live
  where possible: real NewsAPI, GNews and KEV calls, the scheduler under the debug reloader, and
  the MCP server over stdio. It then made the commits.
- **Problems found and fixed during verification:**
  - Flask-Login failed without a `user_loader`.
  - A scheduler design that would have started background jobs during CLI commands.
  - NewsAPI's 24-hour delay causing missed articles, fixed with the 2-day overlap.
  - Other users' topic names leaking onto shared articles.
  - The GNews key appearing in error messages.
  - The MCP token being exposed by flashing it into the session cookie.
- **Later features.** Built the topic suggestions (type-ahead list and starter buttons) and the
  dark interface redesign, then checked every page by rendering it with sample data and taking
  headless-browser screenshots.
- **Perception, history, arcana and investigation checks.** Wrote the four Claude Code skills,
  the matching MCP prompts, the `get_my_bookmarks` tool, storing KEV's reference links and weakness
  types (with the `init-db` upgrade of the KEV table and their display on the article page),
  CVE-ID search that also finds articles citing the ID only in the excerpt, and their tests.
- **Diagnosis.** Confirmed that the SSL errors also affected the app's own API calls, explained how
  Avast's HTTPS scanning causes them, and recommended exceptions rather than disabling certificate
  verification.

**What I did**

- Wrote the project idea, requirements and security goals, and brought in the instructor feedback.
- Made the design decisions when asked:
  - run the scheduler in-process *and* provide CLI commands;
  - demo with Claude Code;
  - pin the MCP SDK below 2.0 to keep FastMCP, as in Mini Project 7;
  - use `# Final Project` as the file header.
- Asked for the topic suggestions feature, and chose the redesign direction: a dark
  "security ops" look, hand-written CSS instead of a framework, and a bigger layout redesign.
- Asked for the MCP page's setup text to be made generic rather than specific to my machine.
- Came up with the "Roll a perception check" briefing idea and asked for it as both a personal
  skill and one that ships with the repo.
- Came up with "Roll a history check" to summarize my bookmarks and recommend what to read first.
- Came up with "Roll an arcana check" for the KEV details and research leads on my bookmarked
  exploits, and decided to store KEV's reference links and weakness types for it, and that it
  should suggest research rather than search the web on its own.
- Asked for the arcana check to recommend investigation checks in its research suggestions, and
  for the arcana and history checks to choose between reading the full article and an
  investigation check, with a side note on the option not picked.
- Came up with "Roll an investigation check" after following up an arcana check by asking what an
  exploit was affecting and who needed to worry about it, and specified what it should cover:
  every article with the CVE, likely related articles without one, and who needs to act and why.
- Signed up for the NewsAPI and GNews keys and set up `.env`.
- Identified Avast antivirus as the likely cause of the SSL and download errors on my machine, and
  fixed them by disabling Avast's Web Shield.
- Concepted the series of "Roll a … check" skills (perception, history, arcana and investigation)
  to be added and shipped with the MCP server.
- Tested the web app by hand: registering, following topics, browsing and filtering the feed, and
  bookmarking articles.
- Tested the MCP server and the skills in Claude Code with my own feed, including the follow-up
  questions that led to the investigation check.
- Took the feed screenshot in this README.

## Known limitations and future work

- **CVE coverage** is limited by excerpts and stories without IDs (see above). A future version
  could match vendor/product names against the KEV catalog, clearly labelled as a lower-confidence
  match.
- **The NewsAPI Developer plan** is for development only. A real deployment would need a paid plan
  or another source.
- **The scheduler runs in the web process** and starts on the first request. A production setup
  would use a separate worker or OS scheduler with `flask fetch-news`.
- **No database migrations** (`init-db` only creates missing tables). Flask-Migrate would be the
  next step if the schema changes.
- **SQLite** is fine for one user's local demo, not for many concurrent users.

## References

- Flask: https://flask.palletsprojects.com/
- Flask-SQLAlchemy: https://flask-sqlalchemy.readthedocs.io/
- Flask-Login: https://flask-login.readthedocs.io/
- Flask-WTF: https://flask-wtf.readthedocs.io/
- APScheduler 3: https://apscheduler.readthedocs.io/en/3.x/
- NewsAPI docs and pricing: https://newsapi.org/docs, https://newsapi.org/pricing
- GNews API docs: https://gnews.io/docs/
- CISA KEV catalog: https://www.cisa.gov/known-exploited-vulnerabilities-catalog
- Model Context Protocol Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Claude Code MCP docs: https://docs.claude.com/en/docs/claude-code/mcp
