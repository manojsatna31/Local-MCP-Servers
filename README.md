# Local MCP Servers — Indian Market Intelligence & College Data

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastMCP](https://img.shields.io/badge/FastMCP-2.x-6E56CF)
![MCP](https://img.shields.io/badge/MCP-1.x-1B1B1B)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

---
![Local MCP Srver](/asserts/Local-MCP-Server.png)
---

Two independent, Python-based **Model Context Protocol (MCP)** servers that expose
real, useful capabilities to any MCP-compatible client (MCP Inspector, Claude
Desktop, `mcphost`, Ollama via an MCP bridge, custom agents):

| Server | What it does | Data source |
| --- | --- | --- |
| **`indian-stock`** | Live quotes, historical OHLCV, company profiles, key stats, news, corporate actions, and NSE/BSE market indices | Yahoo Finance via `yfinance` |
| **`college-info`** | College & student discovery, fee summaries, database introspection, bounded read-only SQL over a local schema | Local SQLite (`college_university.db`) |

**16 tools total** (7 market + 9 college) + **2 MCP resources**.

---
> **MCP Inspector integration**: a convenient way to start both servers, inspect their tool catalogs, execute calls, and review responses.

![Local MCP Srver Test](/asserts/Local-MCP-Server-Test.png)

---

## Table of Contents

1. [What's in the box](#1-whats-in-the-box)
2. [Architecture](#2-architecture)
3. [Servers & Tools](#3-servers--tools)
4. [Technology stack](#4-technology-stack)
5. [Repository structure](#5-repository-structure)
6. [Quick start](#6-quick-start)
7. [Configuration](#7-configuration)
8. [Testing with MCP Inspector](#8-testing-with-mcp-inspector)
9. [Programmatic usage (Python client)](#9-programmatic-usage-python-client)
10. [Connecting with Ollama / mcphost](#10-connecting-with-ollama--mcphost)
11. [Logging](#11-logging)
12. [Security & data limitations](#12-security--data-limitations)
13. [Troubleshooting](#13-troubleshooting)
14. [Design decisions & roadmap](#14-design-decisions--roadmap)

---

## 1. What's in the box

- **Two FastMCP servers** running as separate `stdio` subprocesses, each with its
  own tool catalog and its own data source.
- **A working client layer** (`mcp_client.py` + `mcp_manager.py`) that spawns
  both servers, discovers every tool, and dispatches calls by name.
- **A runnable demo** (`registry_demo.py`) that exercises a stock tool and a
  college tool end-to-end.
- **A ready-to-use MCP catalog** (`mcp_servers/mcp.json`) for MCP Inspector and
  any client that reads the standard `mcpServers` config format.
- **Centralised logging** (`logging_setup.py`) that is *stdio-safe* — logs go to
  **stderr** so they never corrupt the JSON-RPC channel.
- **Read-only safeguards** on the college DB: `PRAGMA query_only = ON`,
  SELECT-only validation, and a hard row cap.

---

## 2. Architecture

```
                     MCP-compatible client
                (Inspector · mcphost · custom app)
                            │
                     MCP  (JSON-RPC over stdio)
                            │
        ┌───────────────────┴───────────────────┐
        │                                       │
    indian-stock                             college-info
    (FastMCP, stdio)                         (FastMCP, stdio)
        │                                       │
   yfinance                            aiosqlite  (query-only)
        │                                       │
   Yahoo Finance                     college_university.db
     (network)                            (local disk)
```

- Each server is an **independent Python process**. Killing or restarting one
  does not affect the other.
- The client launches servers via `mcp_servers/mcp.json` (Inspector) or via
  `StdioTransport` (programmatic client). In both cases the same **venv Python**
  must be used — see [Quick start](#6-quick-start).
- All log output is routed to **stderr**, keeping stdout 100% clean for MCP
  framing. This is what makes stdio transport work reliably.

### Request lifecycle

1. Client spawns the server process (e.g. `python mcp_servers/college_mcp.py`).
2. Server completes `initialize` handshake over stdout (pure JSON-RPC).
3. Client calls `tools/list` → server returns its catalog.
4. Client calls `tools/call` with a tool name and JSON arguments.
5. Server validates, executes, and returns content + structured payload.
6. Errors are returned as structured responses — the server does not crash.

---

## 3. Servers & Tools

### 3.1 `indian-stock`

| Property | Value |
| --- | --- |
| Entry point | `mcp_servers/indian_stock_market_mcp.py` |
| Provider | Yahoo Finance (`yfinance`) |
| Exchanges | NSE (`.NS`, default) · BSE (`.BO`) |
| Timeout | 20 s per network call |
| Concurrency | Blocking `yfinance` calls run in worker threads via `asyncio.to_thread` |
| MCP resource | `stocks://supported` |

**Tools (7)**

| Tool | Purpose | Required args | Optional args |
| --- | --- | --- | --- |
| `get_stock_quote` | Latest quote, day range, P/E, market cap | `symbol` | `exchange` |
| `get_stock_history` | OHLCV table | `symbol` | `period`, `interval`, `limit`, `exchange` |
| `get_stock_news` | Up to 5 recent headlines | `symbol` | `exchange` |
| `get_company_info` | Sector, industry, site, 52-wk range, yield, summary | `symbol` | `exchange` |
| `get_key_stats` | Market cap, P/E, P/B, EPS, ROE, ROA, margins, D/E, beta, yield | `symbol` | `exchange` |
| `get_index` | Index value + daily change | `index_name` | — |
| `get_corporate_actions` | Dividend / split / capital-gains history | `symbol` | `limit`, `exchange` |

**History periods:** `5d` `1mo` `3mo` `6mo` `1y` `2y` `5y` `10y` `ytd` `max`
**Intervals:** `1d` `5d` `1wk` `1mo`

**Index aliases** (configurable, see §7):

```
NIFTY50 / NIFTY_50 / NIFTY · BANKNIFTY / BANK_NIFTY · NIFTYMIDCAP50 · NIFTYIT
NIFTYAUTO · NIFTYPHARMA · NIFTYFMCG · NIFTYMETAL · NIFTYENERGY · NIFTYFIN
NIFTY100 · NIFTY500 · INDIAVIX
```

A raw Yahoo ticker (`^NSEI`, `^NSEBANK`, …) is also accepted.

**Example calls**

```json
{ "symbol": "RELIANCE", "exchange": "NSE" }
```

```json
{ "symbol": "TCS", "period": "5d", "interval": "1d", "limit": 5 }
```

```json
{ "index_name": "NIFTY50" }
```

---

### 3.2 `college-info`

| Property | Value |
| --- | --- |
| Entry point | `mcp_servers/college_mcp.py` |
| Default source | `college_main` |
| Storage | SQLite (query-only) |
| Default DB | `college_db/college_university.db` |
| Row cap | `COLLEGE_MAX_ROWS` (default `200`) |
| MCP resource | `datasources://overview` |

**Tools (9)**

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

**Safeguards**

- `PRAGMA query_only = ON` on every connection.
- `validate_select_async()` rejects anything that does not start with `SELECT`,
  and blocks `INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/REPLACE/ATTACH/DETACH`.
- Hard row cap (`limit` argument clipped to `min(limit, COLLEGE_MAX_ROWS)`).

**Example calls**

```json
{ "city": "Mumbai", "limit": 5 }
```

```json
{ "student_id": "STU20230001" }
```

```json
{ "sql": "SELECT college_id, college_name, city FROM colleges LIMIT 5", "limit": 5 }
```

---

## 4. Technology stack

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.10+ | `asyncio`, `match`, modern type hints |
| MCP framework | **FastMCP 2.x** | Terse tool/resource decorators, stdio transport, pydantic-friendly |
| Market data | `yfinance` | Free NSE/BSE access without API keys |
| Async DB | `aiosqlite` | Non-blocking SQLite on the event loop |
| Validation | `pydantic` v2 | Field aliases, `mode="before"` validators |
| Config | `python-dotenv` | Per-process env vars from `.env` |
| Client | `fastmcp.Client` + `StdioTransport` | One transport per server, `sys.executable` for venv parity |
| Testing | `@modelcontextprotocol/inspector` | Interactive tool explorer |

---

## 5. Repository structure

```
Local-MCP-Severs/
├── mcp_servers/
│   ├── indian_stock_market_mcp.py    # Stock MCP server (7 tools)
│   ├── college_mcp.py                # College MCP server (9 tools)
│   └── mcp.json                      # Catalog for Inspector & other clients
├── Database-setup/
│   ├── college_csv_data/             # CSVs
│   ├── load_and_query.py             # Loader
│   └── README.md
├── college_db/
│   └── college_university.db         # Generated SQLite
├── logging_setup.py                  # Shared logging (stderr-safe)
├── mcp_client.py                     # StdioTransport wrapper
├── mcp_manager.py                    # Tool registry + dispatcher
├── registry_demo.py                  # End-to-end demo runner
├── requirements.txt
├── .env                              # Local env (do not commit)
├── README.md                         # ← this file
└── SETUP.md                          # Detailed setup guide
```

---

## 6. Quick start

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

# 3. Load the college database
python Database-setup/load_and_query.py --load

# 4. Run the end-to-end demo
python .\registry_demo.py

# 5. Or launch the MCP Inspector
npx @modelcontextprotocol/inspector --catalog "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

That is the whole onboarding flow. For a step-by-step walkthrough with
verification checkpoints, see **[SETUP.md](SETUP.md)**.

---

## 7. Configuration

All configuration is via environment variables (`.env` in the project root).

| Variable | Default | Used by | Notes |
| --- | --- | --- | --- |
| `COLLEGE_DB_PATH` | `college_db/college_university.db` | college | Relative paths resolve against **process CWD**; `mcp.json` sets `cwd` explicitly |
| `COLLEGE_MAX_ROWS` | `200` | college | Hard upper bound on `read_query` |
| `INDEX_TICKERS` | built-in defaults | stock | **Single-line JSON object**; see below |
| `LOG_LEVEL` | `INFO` | both | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `LOG_FILE` | `logs/mcp-servers.log` | both | Relative → resolved from **project root** |

### `INDEX_TICKERS` format — read this carefully

`INDEX_TICKERS` must be **one line of valid JSON**, wrapped in **single quotes**:

```dotenv
INDEX_TICKERS='{"NIFTY50":"^NSEI","NIFTY_50":"^NSEI","NIFTY":"^NSEI","BANKNIFTY":"^NSEBANK","BANK_NIFTY":"^NSEBANK","NIFTYMIDCAP50":"^NSEMDCP50","NIFTY_MIDCAP_50":"^NSEMDCP50","NIFTYIT":"^CNXIT","NIFTY_IT":"^CNXIT","NIFTYAUTO":"^CNXAUTO","NIFTY_AUTO":"^CNXAUTO","NIFTYPHARMA":"^CNXPHARMA","NIFTY_PHARMA":"^CNXPHARMA","NIFTYFMCG":"^CNXFMCG","NIFTY_FMCG":"^CNXFMCG","NIFTYMETAL":"^CNXMETAL","NIFTY_METAL":"^CNXMETAL","NIFTYENERGY":"^CNXENERGY","NIFTY_ENERGY":"^CNXENERGY","NIFTYFIN":"^CNXFIN","NIFTY_FIN":"^CNXFIN","NIFTY100":"^CNX100","NIFTY_100":"^CNX100","NIFTY500":"^CNX500","NIFTY_500":"^CNX500","INDIAVIX":"^INDIAVIX","INDIA_VIX":"^INDIAVIX"}'
```

Rules that must **all** hold:

- **One line.** No line breaks inside the value.
- **No spaces around `=`.** `INDEX_TICKERS=…` not `INDEX_TICKERS = …`.
- **Single outer quotes.** They protect the inner double quotes from dotenv.
- **Valid JSON inside.** No trailing comma, no Python `True/False/None`.
- **UTF-8 without BOM.** Re-save from VS Code: *Save with Encoding → UTF-8*.

If the env var is missing or the JSON is malformed, the server falls back to a
small built-in default (`NIFTY50`, `NIFTY_50`, `NIFTY`). The fallback is
intentional — it keeps `get_index` working on a fresh checkout with no `.env`.

---

## 8. Testing with MCP Inspector

**Step 1** — activate `.venv` (Inspector inherits `PATH`, so the venv Python
must be first):

```powershell
.\.venv\Scripts\Activate.ps1
```

**Step 2** — launch the Inspector with your catalog:

```powershell
npx @modelcontextprotocol/inspector --catalog "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

**Step 3** — in the UI:

1. Both **`college-info`** and **`indian-stock`** should appear in *Servers*.
2. Click each → status becomes *Connected*.
3. Open *Tools* → you should see 9 college tools and 7 stock tools.
4. Test:
    - Stock: `get_company_info` with `{"symbol":"TCS"}`
    - Stock: `get_index` with `{"index_name":"NIFTY50"}`
    - College: `list_colleges` with `{"city":"Mumbai","limit":5}`
    - College: `list_tables` with `{}`

**Step 4** — press `Ctrl+C` in the Inspector terminal to shut down both servers.

The same catalog is also usable directly:

```powershell
npx @modelcontextprotocol/inspector python mcp_servers\college_mcp.py
```

...but the `--catalog` form is preferred because it exercises the exact JSON
shape that other MCP clients (including `mcphost` / Ollama) consume.

---

## 9. Programmatic usage (Python client)

`mcp_client.py` + `mcp_manager.py` give you a tiny registry API:

```python
import asyncio
from mcp_manager import create_tool_registry, close_servers, run_tool

async def main():
    servers = [
        "mcp_servers/indian_stock_market_mcp.py",
        "mcp_servers/college_mcp.py",
    ]
    clients, registry = await create_tool_registry(servers)
    try:
        print("\n".join(sorted(registry)))                # all tool names
        print(await run_tool(registry, "get_company_info", {"symbol": "TCS"}))
        print(await run_tool(registry, "list_colleges", {"city": "Mumbai", "limit": 5}))
    finally:
        await close_servers(clients)

asyncio.run(main())
```

Key design point: `mcp_client.connect()` uses

```python
StdioTransport(command=sys.executable, args=[str(server)])
```

— `sys.executable`, not `"python"`. That guarantees the subprocess uses the
**same interpreter (same venv)** as the client, so dependencies like `yfinance`
and `aiosqlite` are always importable. Never hardcode `"python"` there.

Running `python .\registry_demo.py` from the project root executes this exact
flow and prints results for `get_company_info` and `fee_defaulters`.

---

## 10. Connecting with Ollama / mcphost

`mcp_servers/mcp.json` follows the standard `mcpServers` shape that
`mcphost`, Inspector, and most MCP bridges expect. A working example:

```json
{
  "mcpServers": {
    "college-info": {
      "command": "python",
      "args": ["mcp_servers\\college_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs"
    },
    "indian-stock": {
      "command": "python",
      "args": ["mcp_servers\\indian_stock_market_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs"
    }
  }
}
```

---

## 11. Logging

`logging_setup.py` centralises logging for both servers **and** the client.

- **Console handler → `sys.stderr`** (critical: stdout is the MCP wire).
- **Rotating file handler → `logs/mcp-servers.log`** (10 MB × 5 backups).
- Loggers from `uvicorn`, `httpx`, `httpcore`, `openai` are rewritten to
  propagate to the same handlers so third-party noise has a consistent format.
- Config is idempotent: calling `setup_logging()` twice does not duplicate
  handlers.

Every tool logs at least:

- `DEBUG` on entry (arguments, source)
- `INFO` on completion (row count, found/not-found, timing hints)
- `WARNING` on expected failures (timeout, unknown index)
- `ERROR` + stack on unexpected failures — the tool returns a normal error
  string; it does **not** crash the server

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

## 12. Security & data limitations

### College data

- Query-only SQLite connection (`PRAGMA query_only = ON`).
- `SELECT`-only statement validation.
- Hard row cap via `COLLEGE_MAX_ROWS`.
- **These are guardrails, not access control.** Any client authorised to talk
  to the server can read any row returned by a valid `SELECT`. Keep
  `college_university.db` on a trusted machine and connect only trusted
  clients.
- Data may contain student PII (names, contacts, fees, results) — treat
  `logs/mcp-servers.log` as potentially sensitive too.

### Stock data

- Yahoo Finance is **not** a real-time exchange feed. Quotes can lag, market
  cap can be stale, some tickers are wrong. Do not treat output as investment
  advice.
- Every network call has a **20 s timeout** — the server returns an error
  string rather than hanging.

### Deployment boundary

- Both servers are local `stdio` subprocesses. Nothing listens on a TCP port.
- Do not expose either server (or MCP Inspector) to untrusted users without a
  security review.

---

## 13. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: logging_setup` | `sys.path` does not include project root | The `_SCRIPT.parent.parent` + `sys.path.insert` block must run **before** any project-local import |
| `Invalid JSON: trailing characters ... input_value='2026-... INFO ...'` | A logger writes to **stdout** | Ensure `logging_setup.py` console handler uses `sys.stderr` |
| `NameError: name 'json' is not defined` | Missing `import json` in stock server | Add to top imports |
| `json.JSONDecodeError: ... INDEX_TICKERS` | Value in `.env` is not valid JSON | One line, single outer quotes, no trailing comma, UTF-8 no BOM |
| `INDEX_TICKERS` not picked up (fallback used) | Wrong `.env` or stale venv | Log `dotenv file = ...` once; ensure `load_dotenv(PROJECT_ROOT / ".env")` runs before `os.getenv` |
| College tools: *"unable to connect to database"* | `COLLEGE_DB_PATH` relative + wrong CWD | Keep `"cwd"` in `mcp.json` pointed at repo root, or set `COLLEGE_DB_PATH` absolute |
| Inspector shows `Disconnected` | Client inherited a system `python` | Activate `.venv` **before** launching Inspector |
| `Tool X is not registered` | Server failed to start; tool list is empty | Run the server manually (`python mcp_servers/college_mcp.py`) — the real traceback appears on stderr, where Inspector hides it |
| `Fee defaulters returns []` | `min_outstanding` too high or status filter excludes all rows | Try `min_outstanding=0`; `student_fees.payment_status IN ('Partial','Pending')` is hardcoded |
| `get_stock_quote` returns "Could not retrieve data" | Bad ticker, market closed, or Yahoo throttled | Verify symbol + exchange; retry later; use `get_stock_history` to confirm the ticker exists |

**Fastest debugging move:** when a server "connects but tools fail", run it
directly to see the real exception:

```powershell
python .\mcp_servers\college_mcp.py
```

You will get the full traceback on stderr. The MCP client does not surface
stderr by default — which hides import errors and early crashes.

---

## 14. Design decisions & roadmap

### Decisions

- **One process per server.** Isolation between network and local data, and no
  cross-contamination of tool names.
- **stdout is sacred.** Only JSON-RPC frames are written there; everything else
  goes to stderr.
- **Pydantic on the college side.** Structured, typed responses for records;
  the stock side returns Markdown for readability. Mixed, but each is
  appropriate to its consumer.
- **`sys.executable` in the client.** Guarantees venv parity without extra
  configuration.
- **Env vars are strings.** Structured config (`INDEX_TICKERS`) is JSON-encoded
  in `.env` and parsed in code — not a Python literal, not a YAML block.


---

## License

MIT.