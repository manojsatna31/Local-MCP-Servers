# Local MCP Servers — Market, College, Pincode & News Intelligence

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastMCP](https://img.shields.io/badge/FastMCP-4.x-6E56CF)
![MCP](https://img.shields.io/badge/MCP-2.x-1B1B1B)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgreen)
![Platform](https://img.shields.io/badge/Testing_Tool-MCP_Inspector%7C%20mcphost-blue)

---
![Architecture diagram showing FastMCP Indian Stock Market, College SQLite, India Pincode and New Plules servers connected to Ollama and MCP Inspector](/asserts/Local-MCP-Servers-Infographic-new.png)
---


>Four independent, Python-based **Model Context Protocol (MCP)** servers that
expose real capabilities to any MCP-compatible client (MCP Inspector,
`mcphost`, Claude Desktop, custom agents):

| Server | What it does | Data source |
| --- | --- | --- |
| **`indian-stock`** | Live quotes, historical OHLCV, company profiles, key stats, news, corporate actions, NSE/BSE indices | Yahoo Finance via `yfinance` |
| **`college-info`** | College & student discovery, fee summaries, schema introspection, bounded read-only SQL | Local SQLite (`college_university.db`) |
| **`indian-pincode`** | Search the India Pincode Directory by PIN, post office, district, region, circle, or state | Local CSV loaded into in-memory DuckDB |
| **`news-pulse`** | Detect locale and fetch/deduplicate local news from public RSS feeds, optionally extracting full article text | Local JSON feed map plus public RSS and article sources |

**At a glance**

| | |
| --- | --- |
| Tools | **19** (7 stock + 9 college + 1 pincode + 2 news) |
| Resources | **24** endpoints (6 stock + 6 college + 6 pincode + 6 news) |
| Prompts | **14** (4 stock + 4 college + 5 pincode + 1 news) |
| Result shape | **`ToolResult`** — markdown in `content`, typed JSON in `structured_content` |
| Transports | `stdio` (one process per server) |

---
> **MCP Inspector integration**: a convenient way to start all four servers, inspect their tool catalogs, execute calls, and review responses.

![Local MCP Srver Test](/asserts/Local-MCP-Server-Test-New.png)

---

## Table of Contents

1. [What's in the box](#1-whats-in-the-box)
2. [Architecture](#2-architecture)
3. [The `ToolResult` contract](#3-the-toolresult-contract)
4. [Servers & primitives](#4-servers--primitives)
5. [Technology stack](#5-technology-stack)
6. [Repository structure](#6-repository-structure)
7. [Quick start](#7-quick-start)
8. [Configuration](#8-configuration)
9. [Testing with MCP Inspector](#9-testing-with-mcp-inspector)
10. [Programmatic usage](#10-programmatic-usage)
11. [Connecting with Ollama / mcphost](#11-connecting-with-ollama--mcphost)
12. [Logging](#12-logging)
13. [Security & data limitations](#13-security--data-limitations)
14. [Troubleshooting](#14-troubleshooting)
15. [Design decisions & roadmap](#15-design-decisions--roadmap)

---

## 1. What's in the box

- **Four FastMCP servers** running as separate `stdio` subprocesses.
- **The best-practice MCP result shape:** every tool returns a `ToolResult`
  carrying both human-readable **markdown** and machine-readable **typed JSON**.
  LLM clients read the markdown; dashboards and programmatic consumers read the
  JSON. Neither is compromised for the other's sake.
- **Shared Pydantic models** in `model/` — reused by the server, the
  renderers, and (optionally) your own downstream code.
- **A working client layer** (`mcp_client.py` + `mcp_manager.py`) that spawns
  all servers, discovers tools, resources and prompts, and dispatches calls by
  name.
- **A ready-to-use catalog** (`mcp_servers/mcp.json`, `mcp_servers/ollama_mcp.json`)
  for MCP Inspector and any client that reads the standard `mcpServers` config
  format.
- **Centralised, stdio-safe logging** — logs go to **stderr** so they never
  corrupt the JSON-RPC channel.
- **Read-only safeguards** on the college DB: `PRAGMA query_only = ON`,
  `SELECT`-only validation, and a hard row cap.
- **In-memory DuckDB** on the pincode server — the CSV is loaded once at
  startup for millisecond query speeds.

---

## 2. Architecture

![](asserts/mcp-architecture.png)


Each server is an **independent Python process**. Killing one does not affect
the others. Every child is launched with `sys.executable` (the same venv
interpreter as the client) when invoked programmatically, or with `"python"`
from the activated venv when launched via `mcp.json`.

### Request lifecycle

1. Client spawns the server process (e.g. `python mcp_servers/college_mcp.py`).
2. Server completes `initialize` handshake over stdout (pure JSON-RPC).
3. Client calls `tools/list` → server returns its catalog (19 tools total).
4. Client calls `tools/call` with a tool name and JSON arguments.
5. Server validates, executes, and returns a `ToolResult` — markdown plus
   structured content.
6. Errors come back as a `ToolResult` with `is_error=True` and a readable
   markdown message. The server does not crash.

---

## 3. The `ToolResult` contract

Every tool on all four servers returns FastMCP's `ToolResult`:

```python
ToolResult(
    content=[TextContent(type="text", text="<markdown>")],   # for LLMs / chat UIs
    structured_content={...},                                 # for programmatic clients
)
```

| Field | Who uses it | Why |
| --- | --- | --- |
| `content` | LLM clients (Ollama, mcphost, Claude) | Renders cleanly in chat. Tables, headings, bullets. |
| `structured_content` | Dashboards, CLI tools, downstream code | Validated by Pydantic. Typed. No markdown parsing. |

**Why both, not one?**

| | Markdown only | Structured only | **Both (this repo)** |
| --- | --- | --- | --- |
| LLM reads it easily | ✅ | ⚠️ JSON noise | ✅ |
| Pretty in chat UIs | ✅ | ❌ | ✅ |
| Programmatic clients can process it | ❌ parse markdown | ✅ | ✅ |
| Type-safe across the wire | ❌ | ✅ | ✅ |

The MCP spec allows either; **both together** is what FastMCP's `ToolResult` is
designed for and what production multi-client MCP servers do.

**On error** the server returns a `ToolResult` with `content` containing a
readable markdown error (`**Unknown index 'FOO'.** …`) and **no**
`structured_content`. `is_error` on the client-side `CallToolResult` is `True`.

---

## 4. Servers & primitives

### 4.1 `indian-stock`

| Property | Value |
| --- | --- |
| Entry point | `mcp_servers/indian_stock_market_mcp.py` |
| Models | `model/stock_models.py` |
| Provider | Yahoo Finance (`yfinance`) |
| Exchanges | NSE (`.NS`, default) · BSE (`.BO`) |
| Timeout | 20 s per network call |
| Concurrency | Blocking `yfinance` calls run in worker threads (`asyncio.to_thread`) |

**Tools (7)** — all return `ToolResult`

| Tool | Purpose | Required | Optional |
| --- | --- | --- | --- |
| `get_stock_quote` | Latest quote, day range, P/E, market cap | `symbol` | `exchange` |
| `get_stock_history` | OHLCV table | `symbol` | `period`, `interval`, `limit`, `exchange` |
| `get_stock_news` | Up to 5 recent headlines | `symbol` | `exchange` |
| `get_company_info` | Sector, industry, site, 52-wk range, yield, summary | `symbol` | `exchange` |
| `get_key_stats` | Valuation, profitability, leverage, beta | `symbol` | `exchange` |
| `get_index` | Index value + daily change | `index_name` | — |
| `get_corporate_actions` | Dividend / split / capital-gains history | `symbol` | `limit`, `exchange` |

**Resources (5)**

| URI | Purpose |
| --- | --- |
| `stocks://supported` | Supported periods, intervals, tools |
| `stocks://index_aliases` | Live `INDEX_TICKERS` alias → Yahoo ticker map |
| `stocks://exchanges` | NSE / BSE suffix reference |
| `stocks://reference` | One-page reference (periods, intervals, tools) |
| `stocks://sample_symbols` | Well-known NSE symbols to bootstrap |
| `catalog://tools` | Tool catalog (shared URI namespace with college server) |

*(Six entries above because `catalog://tools` is exposed by both servers — the
URI is the same, the content differs. See §4.2.)*

**Prompts (4)**

| Prompt | Args | Use |
| --- | --- | --- |
| `analyze_stock` | `symbol`, `exchange?` | Multi-tool analysis (quote + stats + news + history) |
| `market_snapshot` | `indices?` | Broad-market snapshot over a list of indices |
| `research_company` | `symbol`, `exchange?` | Deep company brief, 1y/5y views |
| `review_dividends` | `symbol`, `exchange?` | Dividend + corporate-actions review |

**Data-safety note:** every numeric field from `yfinance` is passed through
`_finite()`. If Yahoo returns `NaN` (market closed, ticker stale, rate-limited),
the tool returns a **clear markdown error** (`missing: price — market may be
closed`) instead of crashing the JSON serialiser with
`non-finite float (nan) at $.price`.

---

### 4.2 `college-info`

| Property | Value |
| --- | --- |
| Entry point | `mcp_servers/college_mcp.py` |
| Models | `model/college_models.py` |
| Default source | `college_main` |
| Storage | SQLite (query-only) |
| Default DB | `college_db/college_university.db` |
| Row cap | `COLLEGE_MAX_ROWS` (default `200`) |

**Tools (9)** — all return `ToolResult`

| Tool | Purpose | Required | Optional |
| --- | --- | --- | --- |
| `list_colleges` | Filter by city / type | — | `city`, `college_type`, `limit`, `source` |
| `student_profile` | Student + fee + academic summary | `student_id` | `source` |
| `search_students` | Name / college / course / status | — | `name_like`, `college_id`, `course`, `status`, `limit`, `source` |
| `fee_defaulters` | Outstanding fee ≥ threshold | — | `min_outstanding`, `limit`, `source` |
| `college_summary` | Per-college totals | `college_id` | `source` |
| `list_tables` | Available tables | — | `source` |
| `describe_table` | Columns & constraints | `table_name` | `source` |
| `read_query` | Bounded SELECT | `sql` | `limit`, `source` |
| `list_sources` | Configured data sources | — | — |

**Resources (6)**

| URI | Purpose |
| --- | --- |
| `datasources://overview` | Configured data sources |
| `schema://college_db` | Full schema of every table, as Markdown |
| `schema://table/{table_name}` | One table's schema (templated) |
| `stats://college_db` | Row counts per table |
| `catalog://tools` | Tool catalog |
| `colleges://all` | Full list of colleges, Markdown table |

**Prompts (4)**

| Prompt | Args | Use |
| --- | --- | --- |
| `find_colleges` | `city?`, `college_type?` | Guided college discovery |
| `analyze_student` | `student_id` | Deep-dive one student's academics + fees |
| `audit_fee_defaulters` | `min_outstanding?`, `limit?` | Fee-defaulters audit with college-level context |
| `compare_colleges` | `college_a`, `college_b` | Side-by-side comparison |

**Safeguards**

- `PRAGMA query_only = ON` on every connection.
- `validate_select_async()` rejects anything that does not start with `SELECT`,
  and blocks `INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/REPLACE/ATTACH/DETACH`.
- Hard row cap (`limit` clipped to `min(limit, COLLEGE_MAX_ROWS)`).
- `read_query` results are escaped for markdown (`|` → `\|`) so values cannot
  break the rendered table.

**Behavior change from the previous version:** `student_profile`'s
`avg_university_pct` is now `None` (renders as `N/A`) when a student has no
results, instead of being coerced to `0.0`. The old `0.0` was misleading
(students with no results looked like they had a zero average).

---

### 4.3 `indian-pincode`

| Property | Value |
| --- | --- |
| Entry point | `mcp_servers/india_pincode_directory_mcp.py` |
| Models | `model/pincode_model.py` |
| Storage | DuckDB (in-memory) |
| Source | `data/india_pincode_directory_DEC_2026.csv` |
| Load strategy | CSV read once at startup into `CREATE TABLE directory` |
| Concurrency | Synchronous (DuckDB in-memory queries are ms-fast) |

> **Note:** the pincode server uses **synchronous tools** (unlike stock/college,
> which are async). DuckDB in-memory queries are sub-millisecond, so the event
> loop is not blocked in practice. If you swap in a network-backed source later,
> convert to `async` and wrap the call in `asyncio.to_thread`.

**Tools (1)** — returns `ToolResult`

| Tool | Purpose | Required | Optional |
| --- | --- | --- | --- |
| `search_pincode_directory` | Search by PIN, post office name, district, division, region, circle, or state. Ranked: exact district → exact office → substring; ties broken by ascending PIN. | `query` | `limit` (default 10, max 25) |

**Resources (6)** — return **JSON** strings (unlike stock/college, which return markdown)

| URI | Purpose |
| --- | --- |
| `pincode://stats` | Total records, distinct PINs, states, column list |
| `pincode://schema` | Column reference + search guidance |
| `pincode://sample` | First 5 directory rows |
| `pincode://states` | Every state with record count (desc) |
| `pincode://state/{statename}` | District breakdown for one state |
| `pincode://pincode/{code}` | All post offices for one 6-digit PIN |

**Prompts (5)**

| Prompt | Args | Use |
| --- | --- | --- |
| `lookup_pincode_prompt` | `pincode` | Resolve a PIN, report state/district/offices |
| `find_post_offices_prompt` | `district`, `state?` | Group district offices by delivery type |
| `state_overview_prompt` | `state` | State network overview — top districts, totals |
| `pincode_validation_prompt` | `codes` (CSV) | Validate multiple PINs, return status table |
| `nearby_analysis_prompt` | `pincode`, `radius_note?` | Coordinate-safe nearby analysis |

**Data-safety note:** the CSV is loaded with `all_varchar=True` — PIN codes
keep leading zeroes and values like `"NA"` are not misread as nulls. If the
CSV file is missing, the server raises `FileNotFoundError` at startup rather
than serving half-initialized results.

**Ranking logic:** the SQL query computes a `_relevance` column (0 = exact
district match, 8 = fallback). Rows are ordered by `_relevance, pincode`. The
`_relevance` column is dropped before constructing `PincodeRecord`, so it
never leaks into `structured_content`.

---

### 4.4 `news-pulse`

| Property | Value |
| --- | --- |
| Entry point | `mcp_servers/news_pulse_mcp.py` |
| Models | `model/news_models.py` |
| Feed configuration | `data/news_feeds.json` |
| Network sources | Public RSS feeds + optional full-article extraction |
| Concurrency | `asyncio.gather` for RSS and article requests |
| Article limit | Clamped to 1–10 stories |

**Tools (2)** — both return `ToolResult`

| Tool | Purpose | Required | Optional |
| --- | --- | --- | --- |
| `detect_user_locale` | Detect country, region, city and timezone context through IP lookup | — | — |
| `fetch_top_local_news` | Fetch, deduplicate and optionally extract local news | — | `country_code`, `include_full_article` (`True`), `limit` (`10`) |

The news fetcher selects feeds for the requested country code and falls back to
`GLOBAL`. Feed failures are skipped; full-article extraction failures are
discarded in full-text mode, while snippet-only mode retains deduplicated RSS
articles. Invalid or missing feed configuration returns a readable MCP error.

**Resources (6)** — return Markdown or JSON strings

| URI | Purpose |
| --- | --- |
| `news://supported` | Server capabilities and usage overview |
| `news://countries` | Configured countries and feed counts |
| `news://sources` | All configured RSS sources |
| `news://sources/{country_code}` | RSS sources for one country |
| `news://schema` | JSON schema guidance for `fetch_top_local_news` |
| `catalog://tools` | News tool catalog |

**Prompts (1)**

| Prompt | Args | Use |
| --- | --- | --- |
| `summarize_local_news` | `country_code?` | Ask the LLM to fetch and summarize local stories |

---

## 5. Technology stack

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.10+ | `asyncio`, `match`, modern type hints |
| MCP framework | **FastMCP 2.x** | Terse decorators, `ToolResult`, stdio transport, pydantic-friendly |
| Market data | `yfinance` | Free NSE/BSE access without API keys |
| Async DB (college) | `aiosqlite` | Non-blocking SQLite on the event loop |
| In-memory DB (pincode) | `duckdb` | Fast analytical SQL over CSV; ms-latency per query |
| News feeds | `feedparser` + `httpx` | Concurrent RSS fetching and public article requests |
| Article extraction | `trafilatura` | Full-text extraction from news article pages |
| Validation | `pydantic` v2 | `model_dump(mode="json")` gives safe JSON; `_SafeModel` base adds NaN/bytes stripping |
| Config | `python-dotenv` | Per-process env vars from `.env` |
| Client | `fastmcp.Client` + `StdioTransport` | One transport per server, `sys.executable` for venv parity |
| Testing | `@modelcontextprotocol/inspector` | Interactive tool explorer |

---

## 6. Repository structure

```
Local-MCP-Severs/
├── mcp_servers/
│   ├── indian_stock_market_mcp.py     # Stock MCP server (7 tools)
│   ├── college_mcp.py                 # College MCP server (9 tools)
│   ├── india_pincode_directory_mcp.py # Pincode MCP server (1 tool)
│   ├── news_pulse_mcp.py             # News MCP server (2 tools)
│   ├── mcp.json                       # Catalog — "python" from PATH (Inspector, dev)
│   └── ollama_mcp.json                # Catalog — venv interpreter, absolute paths (mcphost, launchers)
├── model/
│   ├── __init__.py
│   ├── stock_models.py                # 10 Pydantic models + 7 markdown renderers
│   ├── college_models.py              # 14 Pydantic models + 9 markdown renderers
│   ├── pincode_model.py               # PincodeRecord
│   └── news_models.py                 # Locale, article and feed models
├── data/
│   ├── india_pincode_directory_DEC_2026.csv
│   └── news_feeds.json                # Country-to-RSS feed configuration
├── Database-setup/
│   ├── college_csv_data/              # CSVs
│   ├── load_and_query.py              # Loader
│   └── README.md
├── tests/
│   ├── __init__.py
│   ├── conftest.py                    # fixtures: temp SQLite DB, fake yfinance, temp pincode CSV
│   ├── test_stock_models.py           # pure models + renderers (no I/O)
│   ├── test_college_models.py         # pure models + renderers (no I/O)
│   ├── test_stock_server.py           # yfinance mocked, 7 tools
│   ├── test_college_server.py         # temp SQLite, 9 tools
│   ├── test_pincode_server.py         # temp CSV, 1 tool
│   ├── test_resources.py              # all server resources
│   ├── test_prompts.py                # all server prompts
│   └── test_integration.py            # spawns all servers, checks counts (slower)
├── college_db/
│   └── college_university.db          # Generated SQLite
├── logging_setup.py                   # Shared logging (stderr-safe)
├── mcp_client.py                      # StdioTransport wrapper
├── mcp_manager.py                     # Tool / resource / prompt registries
├── registry_demo.py                   # End-to-end demo runner
├── requirements.txt
├── .env                               # Local env (do not commit)
├── README.md                          # ← this file
└── SETUP.md                           # Detailed setup guide
```

---

## 7. Quick start

```bash
# 1. Create + activate the venv
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# 2. Install dependencies
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 3. Load the college database (SQLite)
python Database-setup/load_and_query.py --load

# 4. Confirm the pincode CSV is present
Test-Path .\data\india_pincode_directory_DEC_2026.csv   # → True

# 5. Confirm the news feed configuration is present
Test-Path .\data\news_feeds.json                         # → True

# 6. Run the end-to-end demo
python .\registry_demo.py

# 7. Or launch the MCP Inspector
npx @modelcontextprotocol/inspector --catalog "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

For a step-by-step walkthrough with verification checkpoints, see
**[SETUP.md](SETUP.md)**.

---

## 8. Configuration

All configuration is via environment variables (`.env` in the project root).

| Variable | Default | Used by | Notes |
| --- | --- | --- | --- |
| `COLLEGE_DB_PATH` | `college_db/college_university.db` | college | Relative paths resolve against **process CWD**; `mcp.json` sets `cwd` explicitly (see §11) |
| `COLLEGE_MAX_ROWS` | `200` | college | Hard upper bound on `read_query` |
| `INDEX_TICKERS` | built-in defaults | stock | **Single-line JSON object**; see below |
| `LOG_LEVEL` | `INFO` | all | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `LOG_FILE` | `logs/mcp-servers.log` | all | Relative → resolved from **project root** |

**Pincode CSV path:** fixed at `data/india_pincode_directory_DEC_2026.csv`
(relative to `PROJECT_ROOT`, resolved via `__file__`). No env var — the path is
baked into the server. To use a different file, edit `CSV_PATH` at the top of
`mcp_servers/india_pincode_directory_mcp.py`.

**News feed configuration:** `data/news_feeds.json` maps country codes to RSS
source lists:

```json
{
  "IN": [
    {"name": "Example News", "url": "https://example.com/rss"}
  ],
  "GLOBAL": [
    {"name": "World News", "url": "https://example.com/world/rss"}
  ]
}
```

Each country key must contain a list of objects with string `name` and `url`
fields. The path is resolved relative to `PROJECT_ROOT`; a missing file or
invalid JSON produces a readable tool error.

### `INDEX_TICKERS` format

The value must be **one line of valid JSON**, wrapped in **single quotes**:

```dotenv
INDEX_TICKERS='{"NIFTY50":"^NSEI","NIFTY_50":"^NSEI","NIFTY":"^NSEI","BANKNIFTY":"^NSEBANK","BANK_NIFTY":"^NSEBANK","NIFTYMIDCAP50":"^NSEMDCP50","NIFTY_MIDCAP_50":"^NSEMDCP50","NIFTYIT":"^CNXIT","NIFTY_IT":"^CNXIT","NIFTYAUTO":"^CNXAUTO","NIFTY_AUTO":"^CNXAUTO","NIFTYPHARMA":"^CNXPHARMA","NIFTY_PHARMA":"^CNXPHARMA","NIFTYFMCG":"^CNXFMCG","NIFTY_FMCG":"^CNXFMCG","NIFTYMETAL":"^CNXMETAL","NIFTY_METAL":"^CNXMETAL","NIFTYENERGY":"^CNXENERGY","NIFTY_ENERGY":"^CNXENERGY","NIFTYFIN":"^CNXFIN","NIFTY_FIN":"^CNXFIN","NIFTY100":"^CNX100","NIFTY_100":"^CNX100","NIFTY500":"^CNX500","NIFTY_500":"^CNX500","INDIAVIX":"^INDIAVIX","INDIA_VIX":"^INDIAVIX"}'
```

Rules that must **all** hold:

- **One line.** No line breaks inside the value.
- **No spaces around `=`.** `INDEX_TICKERS=…` not `INDEX_TICKERS = …`.
- **Single outer quotes.** They protect the inner double quotes from dotenv.
- **Valid JSON inside.** No trailing comma, no Python `True/False/None`.
- **UTF-8 without BOM.** Re-save from VS Code: *Save with Encoding → UTF-8*.

If the env var is missing or the JSON is malformed, the server raises a clear
`RuntimeError` at startup. If `INDEX_TICKERS` is **unset**, it falls back to a
small built-in default (`NIFTY50`, `NIFTY_50`, `NIFTY`).

---

## 9. Testing with MCP Inspector

Every primitive below is copy-pasteable. Start the Inspector from the project
root with `.venv` active:

```powershell
.\.venv\Scripts\Activate.ps1
npx @modelcontextprotocol/inspector --catalog "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

Open the printed URL. In the **Servers** view you should see **`college-info`**,
**`indian-stock`**, **`indian-pincode`**, and **`news-pulse`**. Click each →
**Connected**.

### 9.1 Tool tests — stock server

For every call below, the **Results** tab shows the markdown block and the
**Structured Output** tab shows the JSON.

| # | Tool | Arguments | Expected in Results | Expected in Structured Output |
| --- | --- | --- | --- | --- |
| S1 | `get_stock_quote` | `{"symbol":"TCS","exchange":"NSE"}` | `## TCS (NSE) — Quote` + 6-row metric table | `{"symbol":"TCS","exchange":"NSE","price":…,"day_change":…,"pe_ratio":…,"market_cap_inr":…}` |
| S2 | `get_stock_history` | `{"symbol":"TCS","period":"5d","interval":"1d","limit":5}` | `## TCS (NSE) — Historical Data` + OHLCV table (≤5 rows) | `{"symbol":"TCS","period":"5d","interval":"1d","rows":[{"date":…,"close":…},…]}` |
| S3 | `get_stock_news` | `{"symbol":"TCS"}` | `## TCS (NSE) — Recent News` + numbered headlines | `{"symbol":"TCS","items":[{"title":…,"source":…,"link":…}]}` |
| S4 | `get_company_info` | `{"symbol":"TCS"}` | `## Tata Consultancy Services Limited (TCS, NSE)` + profile table + summary | `{"symbol":"TCS","sector":"Technology","industry":…,"summary":…}` |
| S5 | `get_key_stats` | `{"symbol":"RELIANCE"}` | `## Reliance Industries Limited (RELIANCE, NSE) — Key Stats` + 15-row metric table | `{"symbol":"RELIANCE","market_cap_inr":…,"pe_trailing":…,"roe_pct":…,"beta":…}` |
| S6 | `get_index` | `{"index_name":"NIFTY50"}` | `## NIFTY50 (^NSEI)` + 6-row table with ▲ or ▼ | `{"index_name":"NIFTY50","ticker":"^NSEI","current":…,"change":…,"change_pct":…}` |
| S7 | `get_corporate_actions` | `{"symbol":"ITC","limit":10}` | `## ITC (NSE) — Corporate Actions` + dividends table | `{"symbol":"ITC","events":[…],"total_dividends":…}` |

### 9.2 Tool tests — college server

| # | Tool | Arguments | Expected in Results | Expected in Structured Output |
| --- | --- | --- | --- | --- |
| C1 | `list_colleges` | `{"city":"Mumbai","limit":5}` | `## Colleges (N found)` + Markdown table | `{"count":N,"colleges":[{"college_id":…,"college_name":…,"city":"Mumbai"}]}` |
| C2 | `list_colleges` | `{}` | Full list (up to 20) | `{"count":N,"colleges":[…]}` |
| C3 | `list_tables` | `{}` | `## Tables (N found)` + bullet list | `{"count":N,"tables":[…]}` |
| C4 | `describe_table` | `{"table_name":"colleges"}` | `## Table: colleges (M columns)` + column table | `{"table":"colleges","column_count":M,"columns":[…]}` |
| C5 | `read_query` | `{"sql":"SELECT college_id, college_name, city FROM colleges LIMIT 3","limit":3}` | `## Query Result` + dynamic 3-column table | `{"row_count":3,"truncated":false,"rows":[…]}` |
| C6 | `college_summary` | `{"college_id":"<an-id-from-C1>"}` | `## <name> (<id>)` + metric table | `{"college_id":…,"actual_students":…,"total_outstanding":…}` |
| C7 | `fee_defaulters` | `{"min_outstanding":200,"limit":10}` | `## Fee Defaulters (N found, outstanding ≥ ₹200.00)` + table | `{"count":N,"min_outstanding":200.0,"defaulters":[…]}` |
| C8 | `search_students` | `{"name_like":"A","limit":5}` | `## Students (N found)` + table | `{"count":N,"students":[…]}` |
| C9 | `list_sources` | `{}` | `## Configured Data Sources (1)` + table | `{"count":1,"sources":[{"id":"college_main","read_only":true}]}` |
| C10 | `student_profile` | `{"student_id":"<an-id-from-C8>"}` | 3 sections: **Identity**, **Academic**, **Fees** | `{"student_id":…,"student_name":…,"payment_status":…,"outstanding_pending_fee":…}` |

### 9.3 Tool tests — pincode server

The pincode server returns **JSON** from resources, and **markdown table +
structured records** from its single tool.

| # | Tool | Arguments | Expected in Results | Expected in Structured Output |
| --- | --- | --- | --- | --- |
| P1 | `search_pincode_directory` | `{"query":"504273","limit":10}` | `Found N post office(s) across M pincode(s) in <district>, <state>:` + Markdown table (Pincode / Post Offices / Type / Delivery) | `{"query":"504273","count":N,"records":[{"pincode":"504273","officename":…,"district":…,"statename":…}]}` |
| P2 | `search_pincode_directory` | `{"query":"Thane","limit":5}` | `Found N post office(s)…` + table | `{"query":"Thane","count":N,"records":[…]}` |
| P3 | `search_pincode_directory` | `{"query":"Telangana","limit":25}` | Table listing Telangana post offices | `{"query":"Telangana","count":N,"records":[…]}` |
| P4 | `search_pincode_directory` | `{"query":"Adilabad","limit":10}` | Table with Adilabad post offices | `{"query":"Adilabad","count":N,"records":[…]}` |
| P5 | `search_pincode_directory` | `{"query":"zzz-nothing","limit":5}` | `No matching post offices found.` | `{"query":"zzz-nothing","count":0,"records":[]}` |

**Ranking check** — search `Thane` and notice that post offices in the
*Thane* district appear before matches in other districts. This confirms the
`CASE _relevance` ordering is working.

### News tool tests

| # | Tool | Arguments | Expected in Results | Expected in Structured Output |
| --- | --- | --- | --- | --- |
| N1 | `detect_user_locale` | `{}` | `## Your Detected Location` with country/code/region/city | `{"country_code":"…","country":"…","region":"…","city":"…"}` |
| N2 | `fetch_top_local_news` | `{"country_code":"IN","include_full_article":true,"limit":3}` | `## Top News for IN — N stories` and article sections | `{"country_code":"IN","count":N,"articles":[{"source":…,"title":…,"link":…,"extraction_mode":…}]}` |
| N3 | `fetch_top_local_news` | `{"include_full_article":false,"limit":3}` | Auto-detects locale and returns RSS-only article rows | `extraction_mode` is `rss_snippet_only` |

### 9.4 Error-path tests — every one should return markdown, not crash

| # | Server | Tool | Arguments | Expected in Results |
| --- | --- | --- | --- | --- |
| E1 | stock | `get_index` | `{"index_name":"NOPE"}` | `**Unknown index 'NOPE'.**` + list of valid aliases |
| E2 | stock | `get_stock_quote` | `{"symbol":"ZZZZZZZZ"}` | `**No data available for ZZZZZZZZ on NSE.**` (or incomplete-data message if Yahoo returns NaN) |
| E3 | college | `student_profile` | `{"student_id":"NOPE"}` | `**Student not found:** \`NOPE\`` |
| E4 | college | `college_summary` | `{"college_id":"NOPE"}` | `**College not found:** \`NOPE\`` |
| E5 | college | `describe_table` | `{"table_name":"nope"}` | `**Unknown table \`nope\`.**` + available list |
| E6 | college | `read_query` | `{"sql":"DROP TABLE colleges"}` | `**Invalid query:** Only SELECT statements are allowed.` |
| E7 | college | `read_query` | `{"sql":"SELECT * FROM students; DELETE FROM students"}` | `**Invalid query:** Forbidden keyword found in SQL` |
| E8 | college | `read_query` | `{"sql":"SELECT * FROM no_such_table"}` | `**Query execution failed:** no such table: no_such_table` |
| E9 | pincode | `search_pincode_directory` | `{"query":"","limit":10}` | `No matching post offices found.` (empty query → empty pattern, no crash) |

For every error path, **Structured Output** should be empty (the `ToolResult`
has no `structured_content` on errors) and the client-side `is_error` flag is
`True`.

### 9.5 Resource tests

In **Resources** tab, click any entry to read it. No arguments for most; the
templated ones take a parameter in the UI.

| # | Server | Resource URI | Expected |
| --- | --- | --- | --- |
| R1 | stock | `stocks://supported` | Multi-line reference text |
| R2 | stock | `stocks://index_aliases` | Markdown table of every alias in your `.env` |
| R3 | stock | `stocks://exchanges` | NSE / BSE table |
| R4 | stock | `stocks://reference` | One-page reference |
| R5 | stock | `stocks://sample_symbols` | 9-sample NSE symbols table |
| R6 | stock | `catalog://tools` | Stock tools table |
| R7 | college | `datasources://overview` | `CONFIGURED DATA SOURCES:` list |
| R8 | college | `schema://college_db` | `# College DB schema` + per-table `## table` blocks |
| R9 | college | `schema://table/students` | `# Table: students` + column table |
| R10 | college | `stats://college_db` | `# College DB row counts` + bullet list |
| R11 | college | `catalog://tools` | College tools table |
| R12 | college | `colleges://all` | Full colleges Markdown table |
| R13 | pincode | `pincode://stats` | JSON: `{"total_records":N,"distinct_pincodes":M,"states":S,"columns":[…]}` |
| R14 | pincode | `pincode://schema` | JSON: `{"columns":{…},"search_hint":"…"}` |
| R15 | pincode | `pincode://sample` | JSON array of 5 sample records |
| R16 | pincode | `pincode://states` | JSON array of `{"state":…,"records":N}` sorted desc |
| R17 | pincode | `pincode://state/TELANGANA` | JSON with district breakdown, or `{"error":…}` for unknown state |
| R18 | pincode | `pincode://pincode/504273` | JSON with `count` + `records` array, or `{"error":…}` for unknown PIN |
| R19 | news | `news://supported` | News server capability overview |
| R20 | news | `news://countries` | Configured country codes and feed counts |
| R21 | news | `news://sources` | Markdown table of every configured RSS source |
| R22 | news | `news://sources/IN` | India sources only |
| R23 | news | `news://schema` | JSON schema guidance for the news fetch tool |
| R24 | news | `catalog://tools` | News tools table |

### 9.6 Prompt tests

In **Prompts** tab, pick a prompt, fill arguments, and Inspector shows the
**expanded prompt text** (it does not execute it — prompts are instructions
for a downstream LLM).

| # | Server | Prompt | Arguments | Expected first line |
| --- | --- | --- | --- | --- |
| P1 | stock | `analyze_stock` | `{"symbol":"TCS"}` | `Analyze \`TCS\` on \`NSE\` using the \`indian-stock\` MCP server.` |
| P2 | stock | `market_snapshot` | `{}` | `Produce a market snapshot …` with `NIFTY50,BANKNIFTY,INDIAVIX` embedded |
| P3 | stock | `research_company` | `{"symbol":"INFY"}` | `Do a deep-dive research brief on \`INFY\` (NSE) …` |
| P4 | stock | `review_dividends` | `{"symbol":"ITC"}` | `Review the dividend and corporate-actions history for \`ITC\` …` |
| P5 | college | `find_colleges` | `{"city":"Mumbai"}` | `You are helping a user find colleges in **Mumbai**.` |
| P6 | college | `analyze_student` | `{"student_id":"STU…"}` | `Analyze student \`STU…\` using the \`college-info\` MCP server.` |
| P7 | college | `audit_fee_defaulters` | `{"min_outstanding":20000,"limit":20}` | `Produce a fee-defaulters audit …` |
| P8 | college | `compare_colleges` | `{"college_a":"C001","college_b":"C002"}` | `Compare colleges \`C001\` and \`C002\` …` |
| P9 | pincode | `lookup_pincode_prompt` | `{"pincode":"504273"}` | `Look up PIN code 504273 using the India Pincode Directory.` |
| P10 | pincode | `find_post_offices_prompt` | `{"district":"Thane"}` | `Find post offices in Thane using search_pincode_directory.` |
| P11 | pincode | `state_overview_prompt` | `{"state":"TELANGANA"}` | `Summarise the postal network for TELANGANA.` |
| P12 | pincode | `pincode_validation_prompt` | `{"codes":"504273,400001"}` | `Validate the following PIN codes against the India Pincode Directory:` |
| P13 | pincode | `nearby_analysis_prompt` | `{"pincode":"504273"}` | `Analyse post offices near PIN code 504273 (approximate radius: 50 km).` |
| P14 | news | `summarize_local_news` | `{"country_code":"IN"}` | `Use the fetch_top_local_news tool for country code 'IN'` |

### 9.7 Quick pass/fail checklist

- [ ] All four servers show **Connected** in the Servers view
- [ ] Stock server: **7 tools** listed, **6 resources** (`stocks://*` + `catalog://tools`), **4 prompts**
- [ ] College server: **9 tools** listed, **6 resources**, **4 prompts**
- [ ] Pincode server: **1 tool** listed, **6 resources**, **5 prompts**
- [ ] News server: **2 tools** listed, **6 resources**, **1 prompt**
- [ ] At least one **stock tool** returns both markdown **and** structured output (use S1)
- [ ] At least one **college tool** returns both markdown **and** structured output (use C1)
- [ ] The **pincode tool** returns both markdown **and** structured output (use P1)
- [ ] The **news tool** returns both markdown **and** structured output (use N2)
- [ ] One **resource** reads successfully from each server (R8, R14, R21)
- [ ] One **prompt** expands with your arguments interpolated (P1, P6, P9, P14)
- [ ] One **error path** returns a readable markdown error (use E3 or E6)

---

## 10. Programmatic usage

`mcp_client.py` + `mcp_manager.py` give you a small registry API:

```python
import asyncio
from mcp_manager import create_tool_registry, close_servers, run_tool

async def main():
    servers = [
        "mcp_servers/indian_stock_market_mcp.py",
        "mcp_servers/college_mcp.py",
        "mcp_servers/india_pincode_directory_mcp.py",
        "mcp_servers/news_pulse_mcp.py",
    ]
    clients, tools, resources, prompts = await create_tool_registry(servers)
    try:
        # all tool names
        print("\n".join(sorted(tools)))
        # call a stock tool
        r1 = await run_tool(tools, "get_company_info", {"symbol": "TCS"})
        # call a college tool
        r2 = await run_tool(tools, "fee_defaulters", {"min_outstanding": 200})
        # call the pincode tool
        r3 = await run_tool(tools, "search_pincode_directory", {"query": "504273"})
        for r in (r1, r2, r3):
            print(r.content[0].text)          # markdown
            print(r.structured_content)       # typed JSON
    finally:
        await close_servers(clients)

asyncio.run(main())
```

`mcp_client.connect()` uses

```python
StdioTransport(command=sys.executable, args=[str(server)])
```

— `sys.executable`, not `"python"`. This guarantees the subprocess runs under
the **same venv interpreter** as the client, so `yfinance`, `aiosqlite`,
`duckdb`, and `model.*` are always importable. Never hardcode `"python"` there.

Running `python .\registry_demo.py` executes this flow and prints results for
one tool from each server.

---

## 11. Connecting with Ollama / mcphost

Two JSON catalogs live in `mcp_servers/`. Pick the one that matches your launcher:

| File | `command` | `args` | Use it for |
| --- | --- | --- | --- |
| `mcp_servers/mcp.json` | `"python"` (resolved from `PATH`) | relative | MCP Inspector, dev machines with `.venv` active |
| `mcp_servers/ollama_mcp.json` | `<venv>\Scripts\python.exe` (absolute) | absolute | `mcphost`, desktop shortcuts, IDEs, Task Scheduler — anything that may not inherit an activated shell |

**Use `ollama_mcp.json` with `mcphost`.** It contains everything the child
process needs to start correctly:

```json
{
  "mcpServers": {
    "college-info": {
      "command": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\.venv\\Scripts\\python.exe",
      "args": ["D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\mcp_servers\\college_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs",
      "type": "stdio"
    },
    "indian-stock": {
      "command": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\.venv\\Scripts\\python.exe",
      "args": ["D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\mcp_servers\\indian_stock_market_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs",
      "type": "stdio"
    },
    "indian-Pincode": {
      "command": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\.venv\\Scripts\\python.exe",
      "args": ["D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\mcp_servers\\india_pincode_directory_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs",
      "type": "stdio"
    },
    "news-pulse": {
      "command": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\.venv\\Scripts\\python.exe",
      "args": ["D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\mcp_servers\\news_pulse_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs",
      "type": "stdio"
    }
  }
}
```

If you clone the repo on a different machine, edit the four absolute paths in
each entry (`command`, `args[0]`, `cwd`). Or regenerate the file — see §11.10.

> **Naming note:** the pincode key in the JSON is `indian-Pincode`
> (mixed case, capital P) — the other keys are lowercase-hyphenated
> (`indian-stock`, `college-info`). The server itself declares
> `FastMCP("Indian PinCode Directory Server")`, so the name that shows up in
> `mcphost`'s startup log is the human-readable one. If you prefer consistency,
> rename the key to `indian-pincode` — nothing depends on the exact casing.

> **Environment variable gotcha:** the college entry in some configs includes
> `"env": { "COLLEGE_DB_PATH": "" }` — an **empty** string. Empty env vars
> do nothing useful; remove the `env` block entirely, or set it to an absolute
> path. See §11.9.

### 11.1 Install mcphost

Go 1.21+ is required. Once:

```powershell
go install github.com/mark3labs/mcphost@latest
```

Make sure the Go bin directory is on `PATH`:

```powershell
# Windows: typically %USERPROFILE%\go\bin
$env:PATH += ";$(go env GOPATH)\bin"
mcphost --version
```

If `mcphost --version` prints a version, the binary is on `PATH`.

### 11.2 Pull a tool-capable model

`mcphost` works with any Ollama model, but only some are reliable at calling tools. Your model choice matters more than you might expect — see §11.6.

```powershell
ollama pull qwen2.5:7b
```

Verify Ollama is running:

```powershell
ollama list        # shows at least one model
```

### 11.3 Run — from any directory, no venv activation needed

```powershell
mcphost -m ollama:qwen2.5:7b --config "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\ollama_mcp.json"
```

You can run this from `C:\Windows\System32`, a desktop shortcut, a VS Code task,
or anywhere else. The JSON pins the venv interpreter and absolute script paths,
so no shell activation is required.

**Expected startup lines:**

```
Loading Ollama model...
Connected to MCP server: college-info
Connected to MCP server: indian-stock
Connected to MCP server: indian-Pincode
Connected to MCP server: news-pulse
Loaded 19 tools
```

If you see `Loaded 19 tools` → the wiring is correct. Whether the model actually
*calls* the tools is a separate question (§11.6).

**What you should NOT see:**

- `transport closed` — a server crashed at import time; run it manually
  (`python mcp_servers\india_pincode_directory_mcp.py`) to see the traceback
- `Loaded 0 tools` — servers connected but no tools were discovered; usually
  means the servers exited immediately after handshake
- `Initialization timeout` — the handshake never completed; typically the
  `command` / `args` / `cwd` paths are wrong for your machine

### 11.4 Sample prompts that work

Start with a **single-tool, single-value** prompt. The model's first job is to
recognize that a tool call is possible.

| # | Prompt | Tool invoked | Expected answer shape |
| --- | --- | --- | --- |
| 1 | `What is the current value of the NIFTY50 index?` | `get_index {"index_name":"NIFTY50"}` | One-paragraph summary quoting Current, Previous Close, Day Change, Day High, Day Low, Open |
| 2 | `Give me the latest quote for HDFCBANK.` | `get_stock_quote {"symbol":"HDFCBANK","exchange":"NSE"}` | Current, Previous Close, Day Change ▼ or ▲, P/E, Market Cap |
| 3 | `List the top 5 colleges in Mumbai.` | `list_colleges {"city":"Mumbai","limit":5}` | Markdown-style numbered list of colleges |
| 4 | `List every table in the college database.` | `list_tables {}` | Bullet list of table names |
| 5 | `Compare the outstanding fees between C001 and C002.` | `college_summary {"college_id":"C001"}` + `college_summary {"college_id":"C002"}` | Side-by-side comparison |
| 6 | `What is the NIFTY999 index value?` | `get_index {"index_name":"NIFTY999"}` → error `**Unknown index 'NIFTY999'.** Try one of: …` | Model reads the error and reports the available aliases — a good behaviour test |
| 7 | `Which post offices are in the 504273 PIN code?` | `search_pincode_directory {"query":"504273"}` | Table/paragraph listing the offices, their types, and delivery status |
| 8 | `Find post offices in Thane district.` | `search_pincode_directory {"query":"Thane","limit":25}` | Numbered list grouped by PIN code |
| 9 | `How many states does the pincode directory cover?` | `search_pincode_directory` (or read `pincode://states`) | Count of states with the top few by record count |

### 11.5 Sample verified transcript (qwen2.5-fast)

```
$ mcphost -m ollama:qwen2.5-fast:latest --config "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\ollama_mcp.json"

Connected to MCP server: college-info
Connected to MCP server: indian-stock
Connected to MCP server: indian-Pincode
Connected to MCP server: news-pulse
Loaded 19 tools

You › Give me the latest quote for HDFCBANK.

⏺ Thinking...

🔧 Executing indian-stock__get_stock_quote
   Arguments: {"symbol":"HDFCBANK"}

📊 Result:
   {"type":"text","data":{"text":"{\"content\":[{\"type\":\"text\",\"text\":\"## HDFCBANK (NSE) — Quote\\n\\n| Metric | Value |\\n| --- | --- |\\n| Current Price | ₹860.80 |\\n...
   \"structuredContent\":{\"day_change\":-4.20,\"day_change_pct\":-0.485,\"day_high\":865,
   \"day_low\":854,\"exchange\":\"NSE\",\"market_cap_inr\":13287478330341.059,
   \"pe_ratio\":18.82,\"prev_close\":865,\"price\":860.80,\"symbol\":\"HDFCBANK\"}}"}}

🤖 Assistant:
The current stock price of HDFCBANK (NSE) is ₹860.80. It has seen a day
change of ▼ -4.20 (-0.49%). The stock reached a day high of ₹865.00 and a
day low of ₹854.00. The P/E ratio is 18.82, and the market capitalization
is ₹1,328,747.83 Cr.
```

Notice how the **tool result shown in the terminal** is a JSON envelope, **but**
the model's answer uses clean prose with the correct numbers. This is expected
— see §11.7.

### 11.6 Model recommendations

Tool-calling reliability varies a lot across Ollama models. This table is based
on real runs against these servers:

| Model | Tool calling | Notes |
| --- | --- | --- |
| `qwen2.5:7b` | ✅ Reliable | Best all-round starter — good balance of speed, RAM, tool reliability |
| `qwen2.5-fast:latest` | ✅ Reliable | Faster variant — the verified run above used this |
| `qwen2.5:14b` | ✅✅ Best | Highest accuracy; needs ~10 GB RAM |
| `qwen3:8b` | ✅✅ Best | Alternative to 2.5; strong tool support |
| `llama3.2:3b` | ✅ Good | Smallest reliable model |
| `mistral:7b` | ⚠️ Inconsistent | Sometimes skips tools, sometimes works |
| `phi4-mini:latest` | ❌ Not reliable | Primarily a reasoning model; often answers in prose without calling tools |
| `gemma2:2b` | ❌ Not usable | Does not call tools |

If the model answers with "I don't have access to real-time data" or invents
numbers instead of calling a tool, the servers are not the problem — the model
is. Switch to `qwen2.5:7b` or larger.

### 11.7 Why the terminal shows JSON but MCP Inspector shows markdown

Both are correct — they're just different views of the same `ToolResult`. The
server returns:

```json
{
  "content":          [ {"type": "text", "text": "<markdown>"} ],
  "structuredContent": {"symbol": "HDFCBANK", "price": 860.80, "pe_ratio": 18.82, ...}
}
```

| Client | What it displays |
| --- | --- |
| **MCP Inspector** → *Results* tab | The **markdown** from `content[0].text` — rendered as a table |
| **MCP Inspector** → *Structured Output* tab | The **JSON** from `structuredContent` |
| **mcphost** | The **whole `CallToolResult`** serialized as a JSON envelope (`content` + `structuredContent`) |

mcphost's *display* is verbose, but its *delivery* to the model is correct —
that's why the model's answer quotes the exact numbers from the data. Every
tool-capable model (qwen2.5, qwen3, llama3.2) parses this envelope without
trouble.

**Do not "fix" this by stripping `structuredContent` from tool responses.**
That would sacrifice the Option B contract (markdown for LLMs, JSON for
programmatic clients) and break the test suite. The mcphost display is
cosmetic; the data is intact.

If a cleaner Ollama experience matters to you, two options:

- **Update mcphost** — newer builds sometimes render `content[0].text`
  prettier. `go install github.com/mark3labs/mcphost@latest`.
- **Use a different client** — Claude Desktop, `mcp-cli`, and most custom
  agents render `content[0].text` directly.

### 11.8 Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `mcphost: command not found` | Go bin dir not on `PATH` | `$env:PATH += ";$(go env GOPATH)\bin"` |
| `Failed to load MCP server 'college-info': initialization timeout or failed: transport error: transport closed` | Child process exited before handshake — usually the paths in `args` don't resolve against the child's CWD | Use **absolute paths** in `args` (as in `ollama_mcp.json`). Verify: `cd C:\Windows\System32; & 'D:\…\.venv\Scripts\python.exe' 'D:\…\mcp_servers\college_mcp.py'` — the server should start and wait silently |
| Same error for `indian-Pincode` | Likely cause: the CSV is missing, so the server raises `FileNotFoundError` at startup | `Test-Path .\data\india_pincode_directory_DEC_2026.csv` → must be `True`. Run the server directly to see the traceback |
| `Loaded 0 tools` (all servers "connected") | Server crashed immediately after handshake | Run the server **directly** (`python mcp_servers\college_mcp.py`) to see the traceback — mcphost hides child stderr |
| `Unable to open database file` when calling a college tool | `cwd` not applied, so the relative `college_db/…` path doesn't resolve | Keep `"cwd"` in the JSON, **or** add `env: {"COLLEGE_DB_PATH": "<absolute>"}` to the college entry (see §11.9) |
| Model doesn't call any tool | Model not tool-trained | Switch to `qwen2.5:7b`, `qwen2.5-fast`, `qwen3:8b`, or `llama3.2:3b` |
| Model calls tool but the answer has wrong numbers | Rare — the model mis-parsed the envelope | Try a larger model; if the values in the `structuredContent` shown on screen are themselves wrong, that's a server data issue (Yahoo returned stale data — retry later) |
| Terminal shows a giant escaped JSON blob | Expected — mcphost displays the full `CallToolResult` | See §11.7 |
| `No matching post offices found.` when querying a valid pincode | The CSV might be stale (e.g. new PINs after the DEC_2026 snapshot) or the query has trailing spaces | Try the raw 6-digit PIN; search by district instead |

**Fastest debugging move** — run the servers directly (bypass mcphost). From
**any** directory:

```powershell
& 'D:\Tech-Work\AI-Tech\Local-MCP-Severs\.venv\Scripts\python.exe' 'D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\college_mcp.py'
& 'D:\Tech-Work\AI-Tech\Local-MCP-Severs\.venv\Scripts\python.exe' 'D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\indian_stock_market_mcp.py'
& 'D:\Tech-Work\AI-Tech\Local-MCP-Severs\.venv\Scripts\python.exe' 'D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\india_pincode_directory_mcp.py'
```

All three should start and **wait silently** — that's the correct behaviour for
stdio MCP. Any traceback you see here is the real bug; fix that first, then
retry mcphost.

### 11.9 Fixing the college DB path if `cwd` is not applied

If your mcphost build doesn't honor `"cwd"` — the college server still starts,
but its first tool call fails with `unable to open database file`. Two ways to
fix:

**Option A — add `COLLEGE_DB_PATH` to the `env` block** (works with any mcphost version):

```json
"college-info": {
  "command": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\.venv\\Scripts\\python.exe",
  "args": ["D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\mcp_servers\\college_mcp.py"],
  "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs",
  "env": {
    "COLLEGE_DB_PATH": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\college_db\\college_university.db"
  }
}
```

**Do not set `COLLEGE_DB_PATH` to an empty string.** That's a common
copy-paste accident — it looks like "configured" but actually breaks the
default. Either delete the `env` block entirely or give it a real absolute
path.

**Option B — make the server CWD-independent** (root-cause fix, recommended):

In `mcp_servers/college_mcp.py`, replace:

```python
DB_PATH = os.getenv("COLLEGE_DB_PATH", "college_db/college_university.db")
```

with:

```python
_raw_db = os.getenv("COLLEGE_DB_PATH", "college_db/college_university.db")
_db_p = Path(_raw_db)
DB_PATH = _db_p if _db_p.is_absolute() else (_PROJECT_ROOT / _db_p).resolve()
```

Now `DB_PATH` is always absolute, computed from the script's location — no
`cwd` and no `env` needed. The college server becomes as self-locating as the
stock server.

The **pincode server already does this** — it resolves its CSV path via
`_PROJECT_ROOT / "data/india_pincode_directory_DEC_2026.csv"`, so it's
CWD-independent today.

### 11.10 Regenerating `ollama_mcp.json` for your own paths

If you clone the repo on a new machine, the paths inside `ollama_mcp.json` will
not match. Easiest fix — run this from the repo root to print the correct JSON:

```powershell
python -c "import json, sys; print(json.dumps({'mcpServers': {k: {'command': sys.executable, 'args': [fr'<repo>\mcp_servers\{file}'], 'cwd': r'<repo>'} for k, file in [('college-info','college_mcp.py'), ('indian-stock','indian_stock_market_mcp.py'), ('indian-pincode','india_pincode_directory_mcp.py'), ('news-pulse','news_pulse_mcp.py')]}}, indent=2))"
```

Or just hand-edit the four absolute paths in each entry:

- `command` — path to your venv's `python.exe` (`Scripts\python.exe` on
  Windows, `bin/python` on macOS/Linux)
- `args[0]` — path to the `.py` server file
- `cwd` — path to the repo root

Verify the file parses before using it:

```powershell
python -c "import json; json.load(open('mcp_servers/ollama_mcp.json')); print('JSON OK')"
```

---

## 12. Logging

`logging_setup.py` centralises logging for all servers **and** the client.

- **Console handler → `sys.stderr`** (critical: stdout is the MCP wire).
- **Rotating file handler → `logs/mcp-servers.log`** (10 MB × 5 backups).
- Third-party loggers (`uvicorn`, `httpx`, `httpcore`, `openai`) rewritten to
  propagate to the same handlers so all log output has one format.
- Config is idempotent: calling `setup_logging()` twice does not duplicate
  handlers.

Every tool logs at least:

- `DEBUG` on entry (arguments, source)
- `INFO` on completion (row count, found/not-found)
- `WARNING` on expected failures (timeout, unknown index)
- `ERROR` + stack on unexpected failures — the tool returns an error
  `ToolResult`; it does **not** crash the server

Change verbosity at runtime:

```powershell
$env:LOG_LEVEL = "DEBUG"
python .\registry_demo.py
```

> **Why stderr matters.** In stdio transport, a single stray byte on stdout
> that is not a JSON-RPC message causes the client to fail with
> `Invalid JSON: trailing characters`. That is exactly what happens if a
> `StreamHandler(sys.stdout)` is installed. This is why `logging_setup.py`'s
> console handler targets `sys.stderr` — do not change it back.

---

## 13. Security & data limitations

### College data

- Query-only SQLite (`PRAGMA query_only = ON`), `SELECT`-only validation, hard
  row cap.
- **These are guardrails, not access control.** Any client authorised to talk
  to the server can read any row returned by a valid `SELECT`.
- Data may contain student PII (names, contacts, fees, results). Treat both
  `college_university.db` and `logs/mcp-servers.log` as sensitive.

### Stock data

- Yahoo Finance is **not** a real-time exchange feed. Quotes can lag, some
  tickers are wrong, and NaN responses are common when markets are closed.
- Every network call has a **20 s timeout**.
- NaN responses are converted to `None` (rendered as `N/A`). If a **required**
  field is missing, the tool returns a readable error instead of crashing.

### Pincode data

- The CSV (`data/india_pincode_directory_DEC_2026.csv`) is a **static snapshot**
  of India Post data. New PIN codes issued after the snapshot date will not
  appear, and retired PINs may still be listed.
- All columns are read as `VARCHAR` — PIN codes keep leading zeroes and values
  like `"NA"` are not silently converted to nulls.
- **Pincode coordinates (`latitude`, `longitude`) are strings**, not numbers,
  and may be empty. Do not do arithmetic on them without checking.
- **No auth.** Like the other servers, this is a local `stdio` subprocess.
  Nothing listens on a port. Do not expose to untrusted users.

### News data

- News articles are fetched from public third-party RSS feeds and article pages.
  Availability, licensing, permissions and content freshness vary by source.
- `include_full_article=true` makes additional HTTP requests and extracts text
  with Trafilatura. Scrape failures are logged and filtered; RSS-only mode can
  avoid article-page requests.
- The server does not cache or persist article text, and its configured feed
  URLs may change or become unavailable.
- Respect source terms and avoid redistributing restricted content; use links
  and summaries where full reproduction is not permitted.

### Deployment boundary

- All four servers are local `stdio` subprocesses. Nothing listens on a TCP
  port.
- Do not expose any server or MCP Inspector to untrusted users without a
  security review.

---

## 14. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: logging_setup` | `sys.path` does not include project root | The `_SCRIPT.parent.parent` + `sys.path.insert` block must run **before** any project-local import |
| `ModuleNotFoundError: model.college_models` (or stock / pincode) | `model/` file missing or not created | All three files in `model/` must exist; `model/__init__.py` marks the package |
| `Invalid JSON: trailing characters ... input_value='2026-... INFO ...'` | A logger writes to **stdout** | Ensure `logging_setup.py` console handler uses `sys.stderr` |
| `NameError: name 'json' is not defined` | Missing `import json` in stock server | Add to top imports |
| `ConnectionClosedError` when connecting a server | Child crashed at import | Run `python .\mcp_servers\<file>.py` **directly** to see the real traceback — the MCP client swallows child stderr by default |
| `FileNotFoundError: Pincode CSV not found` | `data/india_pincode_directory_DEC_2026.csv` is missing | Place the CSV at the expected path — the server checks at startup and fails fast |
| `Tool result contains a non-finite float (nan) at $.price` | `yfinance` returned NaN | Already fixed in stock server via `_finite()`; if you add a new tool, use `_finite()` on every numeric from yfinance |
| `json.JSONDecodeError: ... INDEX_TICKERS` | Value in `.env` is not valid JSON | One line, single outer quotes, no trailing comma, UTF-8 no BOM |
| `INDEX_TICKERS` not picked up (fallback used) | Wrong `.env` or stale venv | Log `dotenv file = ...` once; ensure `load_dotenv(PROJECT_ROOT / ".env")` runs before `os.getenv` |
| College tools: *"unable to connect to database"* | `COLLEGE_DB_PATH` relative + wrong CWD | Keep `"cwd"` in `mcp.json` at repo root, or set `COLLEGE_DB_PATH` absolute; **do not** set it to an empty string |
| Inspector shows `Disconnected` | Client inherited a system `python` | Activate `.venv` **before** launching Inspector |
| Tool call fails with empty catalog | Server failed mid-startup | Run the server manually — see "Fastest debugging move" below |
| Markdown tables look broken in a specific client | That client doesn't render markdown | Use `structured_content` instead — it is always returned |
| `fee_defaulters` returns empty list | `min_outstanding` too high or status filter excludes all rows | Try `min_outstanding=0`; `payment_status IN ('Partial','Pending')` is hardcoded |
| `No matching post offices found.` | Query empty, or PIN/district genuinely not in the CSV | Try a different spelling; search by district; verify CSV is loaded (`pincode://stats` resource) |
| Pincode resource returns `{"error": "..."}` | Requested state or PIN not in the directory | Confirm spelling; try `pincode://states` to see available state names |

**Fastest debugging move:** when a server "connects but tools fail", run it
directly to see the real exception:

```powershell
python .\mcp_servers\college_mcp.py
python .\mcp_servers\indian_stock_market_mcp.py
python .\mcp_servers\india_pincode_directory_mcp.py
python .\mcp_servers\news_pulse_mcp.py
```

You will get the full traceback on stderr. The MCP client does not surface
child stderr by default — which hides import errors and early crashes.

---

## 15. Design decisions & roadmap

### Decisions

- **One process per server.** Isolation between network, local DB, and static
  CSV data; no cross-contamination of tool names.
- **`ToolResult` for every tool.** Markdown for LLMs and chat UIs, structured
  JSON for programmatic clients. Neither audience is forced to parse the other.
- **Pydantic models in `model/`.** Shared across server, renderers, and any
  downstream code. `_SafeModel.model_dump` strips NaN/Inf/bytes so JSON
  serialisation can never crash the wire.
- **Markdown renderers are pure functions.** No I/O, no formatting logic
  scattered in tool bodies.
- **stdout is sacred.** Only JSON-RPC frames; everything else goes to stderr.
- **`sys.executable` in the client.** Guarantees venv parity without extra
  configuration.
- **Env vars are strings.** Structured config (`INDEX_TICKERS`) is JSON-encoded
  in `.env` and parsed in code — not a Python literal, not YAML.
- **`_finite()` on every yfinance number.** NaN from Yahoo is a fact of life;
  we turn it into a clear error instead of a serialisation crash.
- **DuckDB for the pincode directory.** The CSV is read once at startup into
  an in-memory table with `all_varchar=True`. Analytical SQL (ranking,
  grouping, state rollups) runs at millisecond latency. Alternative
  (pandas) would be slower and lose the leading-zero guarantee on PIN codes.
- **Pincode resources return JSON, not markdown.** Unlike stock/college
  resources (which return prose Markdown for LLMs), the pincode resources
  return structured JSON — they are designed for programmatic lookups
  (`pincode://pincode/{code}` → all offices for a code). LLM clients can
  still consume the JSON; it's just less pretty. The pincode **tool** returns
  markdown + structured content, same as everyone else.
- **Pincode tools are synchronous.** DuckDB in-memory queries complete in
  under a millisecond, so `def` is safe and simpler than `async def`. If you
  later move to a network source, wrap the call in `asyncio.to_thread` and
  convert the tool to `async def`.

### Roadmap (not implemented)

- Automated tests for the pincode server (see `tests/test_pincode_server.py`
  if present; add alongside `test_stock_server.py` / `test_college_server.py`).
- `mcp.json` variant with explicit venv interpreter path for `mcphost`
  without activation.
- A `tools.json` manifest describing each tool for non-MCP consumers.
- Optional auth wrapper for the college server (mTLS or shared secret) if ever
  exposed beyond localhost.
- `dump-schema` CLI that generates `describe_table` output as Markdown for
  README embedding.
- Structured request tracing (spans per tool call in the log).
- Docker image with all four servers (one container, one `docker run` per
  server; `-v` for `college_db/`).

---

## License

MIT.