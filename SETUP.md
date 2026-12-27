# SETUP — From Zero to a Working MCP Server Suite

This guide walks you through **every** step needed to go from a fresh clone to
calling your first MCP tool. Follow it in order; each section ends with a
**Verify** block so you know you are ready to move on.

Estimated time: **10 minutes**.

---

## 0. Prerequisites

| Requirement | Minimum | Check |
| --- | --- | --- |
| Python | 3.10 | `python --version` |
| pip | any recent | `python -m pip --version` |
| Node.js | 18+ | `node --version` |
| npm | 9+ | `npm --version` |
| Git | any | `git --version` |
| Internet | yes | required for `yfinance` and `npx` |

If any command is missing, install the matching runtime before continuing.

---

## 1. Get the code

```powershell
git clone <your-repo-url> Local-MCP-Severs
cd Local-MCP-Severs
```

**Verify:** you are inside the repository root and the key files exist.

```powershell
Test-Path .\mcp_servers\college_mcp.py              # → True
Test-Path .\mcp_servers\indian_stock_market_mcp.py  # → True
Test-Path .\mcp_servers\india_pincode_directory_mcp.py # → True
Test-Path .\mcp_servers\news_pulse_mcp.py           # → True
Test-Path .\model\stock_models.py                   # → True
Test-Path .\model\college_models.py                 # → True
Test-Path .\model\news_models.py                    # → True
Test-Path .\model\__init__.py                       # → True
```

All listed paths must be `True`. If any is `False`, restore the missing file
from the repository before continuing.

---

## 2. Create the Python environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activation script:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Verify** — your prompt is now prefixed with `(.venv)`.

Confirm the interpreter that `python` resolves to is inside `.venv`:

```powershell
(Get-Command python).Source
# expected: D:\Tech-Work\AI-Tech\Local-MCP-Severs\.venv\Scripts\python.exe
```

macOS / Linux: `which python` → `.../Local-MCP-Severs/.venv/bin/python`.

> **Every time you open a new terminal**, re-activate `.venv` before running
> anything in this project. The MCP Inspector inherits `PATH`, so a
> deactivated shell is the #1 reason tools "fail to connect".

---

## 3. Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**Verify:**

```powershell
python -c "import fastmcp, aiosqlite, yfinance, pydantic, dotenv, pandas, duckdb, feedparser, httpx, trafilatura; print('Deps OK')"
```

You should see `Deps OK`.

> Do **not** run `pip freeze > requirements.txt` — it would overwrite pinned
> versions with machine-specific packages.

### 3.1 Install test dependencies

The test runner and coverage plugin are development-only dependencies. Install
them separately from the runtime packages:

```powershell
python -m pip install -r requirements-dev.txt
```

Run the test suite from the repository root:

```powershell
python -m pytest -v
```

To run tests and generate an HTML coverage report:

```powershell
python -m pytest -v --cov=. --cov-report=html
```

Open `htmlcov\index.html` to view the report.

---

## 4. Load the college database

The college server expects the SQLite file at:

```
college_db/college_university.db
```

From the repository root:

```powershell
python Database-setup\load_and_query.py --load
```

**Verify:**

```powershell
Test-Path .\college_db\college_university.db                 # → True
(Get-Item .\college_db\college_university.db).Length         # → > 0
```

Sanity-check the schema:

```powershell
python -c "import sqlite3; c=sqlite3.connect('college_db/college_university.db'); print([r[0] for r in c.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")])"
```

Expected: `['colleges', 'students', 'faculty', 'staff', 'departments', 'student_fees', 'college_exams', 'university_results', …]`.

---

## 4.1 Verify the news feed configuration

The news server reads its country-to-RSS feed map from:

```text
data/news_feeds.json
```

Verify and inspect it:

```powershell
Test-Path .\data\news_feeds.json  # → True
python -c "import json; d=json.load(open('data/news_feeds.json', encoding='utf-8')); print(sorted(d))"
```

Expected country codes include at least `GLOBAL` and `IN`. Each country value
must be a list of objects containing string `name` and `url` fields. Invalid
JSON or an invalid feed structure will produce a readable news-tool error.

---

## 5. Configure `.env`

Create `.env` in the **repository root** from the checked-in example. Run this
from the repository root and only if `.env` does not already exist:

```powershell
Copy-Item .\.env-example .\.env
```

macOS / Linux:

```bash
cp .env-example .env
```

Then open `.env` and adjust the values for your machine. The example already
contains logging settings, the default college database path and row limit,
and the stock index map. Do not commit your local `.env` file.

### 5.1 Minimal `.env` (server runs, uses built-in defaults)

```dotenv
LOG_LEVEL=INFO
LOG_FILE=logs/mcp-servers.log
COLLEGE_DB_PATH=college_db/college_university.db
COLLEGE_MAX_ROWS=200
```

If you prefer a minimal configuration instead of the example, these settings
are sufficient to start the servers. `INDEX_TICKERS` will fall back to the
built-in default aliases (`NIFTY50`, `NIFTY_50`, `NIFTY`).

### 5.2 Full `.env` (with a custom `INDEX_TICKERS` map)

Add **exactly one** line for `INDEX_TICKERS`. The value must be a
**single-line JSON object** wrapped in **single quotes**:

```dotenv
INDEX_TICKERS='{"NIFTY50":"^NSEI","NIFTY_50":"^NSEI","NIFTY":"^NSEI","BANKNIFTY":"^NSEBANK","BANK_NIFTY":"^NSEBANK","NIFTYMIDCAP50":"^NSEMDCP50","NIFTY_MIDCAP_50":"^NSEMDCP50","NIFTYIT":"^CNXIT","NIFTY_IT":"^CNXIT","NIFTYAUTO":"^CNXAUTO","NIFTY_AUTO":"^CNXAUTO","NIFTYPHARMA":"^CNXPHARMA","NIFTY_PHARMA":"^CNXPHARMA","NIFTYFMCG":"^CNXFMCG","NIFTY_FMCG":"^CNXFMCG","NIFTYMETAL":"^CNXMETAL","NIFTY_METAL":"^CNXMETAL","NIFTYENERGY":"^CNXENERGY","NIFTY_ENERGY":"^CNXENERGY","NIFTYFIN":"^CNXFIN","NIFTY_FIN":"^CNXFIN","NIFTY100":"^CNX100","NIFTY_100":"^CNX100","NIFTY500":"^CNX500","NIFTY_500":"^CNX500","INDIAVIX":"^INDIAVIX","INDIA_VIX":"^INDIAVIX"}'
```

**Rules** — breaking any one of these causes dotenv to fail or the JSON to be
malformed:

- ❌ Multi-line (`KEY = [ ... ]`, or a wrapped JSON value)
- ❌ Space around `=` (`INDEX_TICKERS = {...}`) — some dotenv versions reject it
- ❌ Python literal (`{'k': 'v'}`) — must be JSON (double quotes)
- ❌ Trailing comma before `}` — invalid JSON
- ❌ Outer double quotes around the JSON — conflicts with the JSON's own quotes
- ❌ UTF-16 or UTF-8 with BOM — save the file as **UTF-8**
- ✅ `INDEX_TICKERS='{"k":"v",...}'` — one line, single quotes outside, JSON inside

### 5.3 Verify dotenv parsing

Run this once from the repo root:

```powershell
python -c "from dotenv import find_dotenv, dotenv_values; import json; p=find_dotenv(); print('file   =', p); v=dotenv_values(p).get('INDEX_TICKERS'); print('raw    =', repr(v)[:120]); print('parsed =', 'OK' if v and json.loads(v) else 'FALLBACK (not set or empty)')"
```

Expected output:

```
file   = D:\Tech-Work\AI-Tech\Local-MCP-Severs\.env
raw    = '{"NIFTY50":"^NSEI",...}'
parsed = OK
```

If `file = ''` → dotenv cannot find `.env`. Check that the filename is exactly
`.env` (not `.env.txt`), and that it lives in the repo root.

If you see `python-dotenv could not parse statement` warnings → see §12.1.

---

## 6. Configure `mcp_servers/mcp.json`

This file is consumed by MCP Inspector, `mcphost`, and any compatible client.
Replace the `cwd` values with **your** absolute repo path.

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
    },
    "indian-pincode": {
      "command": "python",
      "args": ["mcp_servers\\india_pincode_directory_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs"
    },
    "news-pulse": {
      "command": "python",
      "args": ["mcp_servers\\news_pulse_mcp.py"],
      "cwd": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs"
    }
  }
}
```

Notes:

- On **macOS / Linux**, use forward slashes: `"mcp_servers/college_mcp.py"`,
  `"cwd": "/home/you/Local-MCP-Severs"`.
- `"command": "python"` resolves from `PATH`. **Activate `.venv` first**
  (see §2) — otherwise your system Python lacks the dependencies.
- If you cannot activate the venv in the launching terminal, use the venv's
  absolute interpreter path:

  ```json
  "command": "D:\\Tech-Work\\AI-Tech\\Local-MCP-Severs\\.venv\\Scripts\\python.exe"
  ```

- `"cwd"` is **required** for `college-info`: its default DB path is relative
  (`college_db/college_university.db`). With `cwd` pointed at the repo root
  it resolves correctly regardless of where the client was started.

---

## 7. Smoke-test the servers (run each directly)

Before touching Inspector, run each server **directly** to catch import and
config errors on the terminal. The MCP client hides child stderr by default,
so this is the fastest way to see a real traceback.

### 7.1 College server

```powershell
python .\mcp_servers\college_mcp.py
```

**Expected:** the process starts and *waits* (it does not print to stdout —
that is correct for stdio MCP). **Any Python traceback you see here is the real
bug** — fix it before moving on. Press `Ctrl+C` to stop.

### 7.2 Stock server

```powershell
python .\mcp_servers\indian_stock_market_mcp.py
```

Same behaviour. You should see **no** `python-dotenv could not parse`
warnings and **no** traceback. If you do, revisit §5.

### 7.3 Pincode server

```powershell
python .\mcp_servers\india_pincode_directory_mcp.py
```

The process should start and wait.

### 7.4 News server

```powershell
python .\mcp_servers\news_pulse_mcp.py
```

The process should start without a traceback. A valid feed file, RSS network
access and article extraction dependencies are required for live news calls.

> **Why run directly?** When a server "connects but tools fail", the MCP
> client typically reports only `ConnectionClosedError` — the real exception
> is on the child process's stderr, which the client discards. Running the
> server manually is the fastest way to see it.

---

## 8. Run the end-to-end demo

```powershell
python .\registry_demo.py
```

**Expected output** (truncated):

```
Connected to: mcp_servers/indian_stock_market_mcp.py  (Indian Stock Market Server v1.0.0)
Connected to: mcp_servers/college_mcp.py              (College Info Server v1.0.0)

Available Tools
----------------
[Indian Stock Market Server] get_stock_quote — Get the live stock quote for an Indian company.
[Indian Stock Market Server] get_stock_history — Get historical OHLCV data for an Indian stock.
... (7 stock tools)
[College Info Server] list_colleges — List colleges, with optional city and college-type filters.
... (9 college tools)

Validating Resources
----------------
[Indian Stock Market Server] supported → stocks://supported
... (5 stock resources + shared catalog://tools)
[College Info Server] sources_overview → datasources://overview
... (6 college resources)

Validating Prompts
----------------
[Indian Stock Market Server] analyze_stock(symbol, exchange)
[Indian Stock Market Server] market_snapshot(indices)
[Indian Stock Market Server] research_company(symbol, exchange)
[Indian Stock Market Server] review_dividends(symbol, exchange)
[College Info Server] find_colleges(city, college_type)
[College Info Server] analyze_student(student_id)
[College Info Server] audit_fee_defaulters(min_outstanding, limit)
[College Info Server] compare_colleges(college_a, college_b)
```

### 8.1 Confirm the counts

The registry demo section headers should each list:

| Section | Expected |
| --- | --- |
| Available Tools | **19** entries (7 stock + 9 college + 1 pincode + 2 news) |
| Validating Resources | **24** entries (6 stock + 6 college + 6 pincode + 6 news) |
| Validating Prompts | **14** entries (4 stock + 4 college + 5 pincode + 1 news) |

If prompts are **not 14** — for example 2 entries named after resources — see §12.2.

### 8.2 Confirm the `ToolResult` shape (markdown + structured)

The last block of the demo prints tool results. You should see a **markdown
table** followed by a one-line summary of the structured content:

```
Tool Result — get_company_info:

## Tata Consultancy Services Limited (TCS, NSE)
...
_structured_content keys: dividend_yield_pct, exchange, ..._
```

If you see a `CallToolResult(...)` repr instead — the demo's `print(result)`
needs the `show_result()` helper. Add it as shown in §10.1.

---

## 9. Test with MCP Inspector

**Step 1 — activate the venv** (Inspector inherits `PATH`):

```powershell
.\.venv\Scripts\Activate.ps1
```

**Step 2 — launch Inspector with the catalog:**

```powershell
npx @modelcontextprotocol/inspector --catalog "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

**Step 3 — connect:**

1. `college-info`, `indian-stock`, `indian-pincode`, and `news-pulse` appear in **Servers**.
2. Click each → status becomes **Connected**.
3. Open **Tools** → **7 stock + 9 college + 1 pincode + 2 news tools**.

**Step 4 — call tools and inspect both tabs.** Each tool call has two tabs
that must **both** be populated for a success path:

- **Results** tab — the markdown block
- **Structured Output** tab — the typed JSON

### 9.1 Stock server — first tool calls

Call these in order. For each, confirm **both** tabs are populated:

| # | Tool | Arguments | Results tab shows | Structured Output tab shows |
| --- | --- | --- | --- | --- |
| S1 | `get_stock_quote` | `{"symbol":"TCS","exchange":"NSE"}` | `## TCS (NSE) — Quote` + 6-row metric table | `{"symbol":"TCS","exchange":"NSE","price":…,"day_change":…}` |
| S2 | `get_index` | `{"index_name":"NIFTY50"}` | `## NIFTY50 (^NSEI)` + 6-row table with ▲ or ▼ | `{"index_name":"NIFTY50","ticker":"^NSEI","current":…}` |
| S3 | `get_company_info` | `{"symbol":"TCS"}` | `## Tata Consultancy Services Limited (TCS, NSE)` + profile table + summary | `{"symbol":"TCS","sector":"Technology",…}` |
| S4 | `get_key_stats` | `{"symbol":"RELIANCE"}` | `## Reliance Industries Limited (RELIANCE, NSE) — Key Stats` + 15-row metric table | `{"symbol":"RELIANCE","pe_trailing":…,"roe_pct":…}` |
| S5 | `get_stock_history` | `{"symbol":"TCS","period":"5d","interval":"1d","limit":5}` | `## TCS (NSE) — Historical Data` + OHLCV table (≤5 rows) | `{"symbol":"TCS","rows":[{"date":…,"close":…},…]}` |
| S6 | `get_stock_news` | `{"symbol":"TCS"}` | `## TCS (NSE) — Recent News` + numbered headlines | `{"symbol":"TCS","items":[{"title":…},…]}` |
| S7 | `get_corporate_actions` | `{"symbol":"ITC","limit":10}` | `## ITC (NSE) — Corporate Actions` + dividends table | `{"symbol":"ITC","events":[…],"total_dividends":…}` |

### 9.2 College server — first tool calls

| # | Tool | Arguments | Results tab shows | Structured Output tab shows |
| --- | --- | --- | --- | --- |
| C1 | `list_colleges` | `{"city":"Mumbai","limit":5}` | `## Colleges (N found)` + Markdown table | `{"count":N,"colleges":[{"college_id":…,"city":"Mumbai"}]}` |
| C2 | `list_tables` | `{}` | `## Tables (N found)` + bullet list | `{"count":N,"tables":[…]}` |
| C3 | `describe_table` | `{"table_name":"colleges"}` | `## Table: colleges (M columns)` + column table | `{"table":"colleges","column_count":M,"columns":[…]}` |
| C4 | `read_query` | `{"sql":"SELECT college_id, college_name, city FROM colleges LIMIT 3","limit":3}` | `## Query Result` + dynamic table | `{"row_count":3,"truncated":false,"rows":[…]}` |
| C5 | `fee_defaulters` | `{"min_outstanding":200,"limit":10}` | `## Fee Defaulters (N found, outstanding ≥ ₹200.00)` + table | `{"count":N,"min_outstanding":200.0,"defaulters":[…]}` |
| C6 | `search_students` | `{"name_like":"A","limit":5}` | `## Students (N found)` + table | `{"count":N,"students":[…]}` |
| C7 | `list_sources` | `{}` | `## Configured Data Sources (1)` + table | `{"count":1,"sources":[{"id":"college_main","read_only":true}]}` |

Then two more that need IDs from C1/C6:

| # | Tool | Arguments | Expected |
| --- | --- | --- | --- |
| C8 | `college_summary` | `{"college_id":"<an-id-from-C1>"}` | `## <name> (<id>)` + metric table |
| C9 | `student_profile` | `{"student_id":"<an-id-from-C6>"}` | 3 sections: **Identity**, **Academic**, **Fees** |

### 9.3 News server — first tool calls

| # | Tool | Arguments | Results tab shows | Structured Output tab shows |
| --- | --- | --- | --- | --- |
| N1 | `detect_user_locale` | `{}` | `## Your Detected Location` and country details | `{"country_code":"…","country":"…","region":"…","city":"…"}` |
| N2 | `fetch_top_local_news` | `{"country_code":"IN","include_full_article":true,"limit":3}` | `## Top News for IN — N stories` and article sections | `{"country_code":"IN","count":N,"articles":[{"source":…,"title":…}]}` |
| N3 | `fetch_top_local_news` | `{"include_full_article":false,"limit":3}` | Locale is detected automatically; RSS stories are listed | `extraction_mode` is `rss_snippet_only` |

### 9.4 Error-path tests — must return markdown, not crash

Try these and confirm the **Results** tab shows a readable markdown error.
**Structured Output** should be **empty** (error results carry no structured
content). `is_error` on the client is `True`.

| # | Server | Tool | Arguments | Expected in Results |
| --- | --- | --- | --- | --- |
| E1 | stock | `get_index` | `{"index_name":"NOPE"}` | `**Unknown index 'NOPE'.**` + list of valid aliases |
| E2 | college | `student_profile` | `{"student_id":"NOPE"}` | `**Student not found:** \`NOPE\`` |
| E3 | college | `college_summary` | `{"college_id":"NOPE"}` | `**College not found:** \`NOPE\`` |
| E4 | college | `describe_table` | `{"table_name":"nope"}` | `**Unknown table \`nope\`.**` + available list |
| E5 | college | `read_query` | `{"sql":"DROP TABLE colleges"}` | `**Invalid query:** Only SELECT statements are allowed.` |
| E6 | college | `read_query` | `{"sql":"SELECT * FROM students; DELETE FROM students"}` | `**Invalid query:** Forbidden keyword found in SQL` |
| E7 | college | `read_query` | `{"sql":"SELECT * FROM no_such_table"}` | `**Query execution failed:** no such table: no_such_table` |

### 9.5 Resource tests

In the **Resources** tab, click an entry to read it. The templated one
(`schema://table/{table_name}`) prompts for a table name in the UI.

| # | Server | Resource URI | Expected |
| --- | --- | --- | --- |
| R1 | stock | `stocks://supported` | Multi-line reference |
| R2 | stock | `stocks://index_aliases` | Markdown table of aliases from your `.env` |
| R3 | stock | `stocks://exchanges` | NSE / BSE table |
| R4 | stock | `stocks://reference` | One-page reference |
| R5 | stock | `stocks://sample_symbols` | 9-symbol table |
| R6 | stock | `catalog://tools` | Stock tools table |
| R7 | college | `datasources://overview` | `CONFIGURED DATA SOURCES:` list |
| R8 | college | `schema://college_db` | `# College DB schema` + per-table blocks |
| R9 | college | `schema://table/students` | `# Table: students` + column table |
| R10 | college | `stats://college_db` | `# College DB row counts` |
| R11 | college | `catalog://tools` | College tools table |
| R12 | college | `colleges://all` | Full colleges Markdown table |
| R13 | pincode | `pincode://stats` | JSON statistics |
| R14 | pincode | `pincode://schema` | JSON column and search guidance |
| R15 | pincode | `pincode://pincode/504273` | JSON records for a PIN |
| R16 | news | `news://supported` | News server overview |
| R17 | news | `news://countries` | Country codes and feed counts |
| R18 | news | `news://sources/IN` | India RSS source table |
| R19 | news | `news://schema` | News tool JSON schema guidance |
| R20 | news | `catalog://tools` | News tools table |

### 9.6 Prompt tests

In the **Prompts** tab, pick a prompt, fill arguments, and Inspector shows the
**expanded prompt text** (it does not execute — prompts are instructions for a
downstream LLM).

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
| P9 | news | `summarize_local_news` | `{"country_code":"IN"}` | `Use the fetch_top_local_news tool for country code 'IN'` |

### 9.7 Quick pass/fail checklist

- [ ] All four servers show **Connected**
- [ ] Stock server: **7 tools**, **6 resources**, **4 prompts**
- [ ] College server: **9 tools**, **6 resources**, **4 prompts**
- [ ] Pincode server: **1 tool**, **6 resources**, **5 prompts**
- [ ] News server: **2 tools**, **6 resources**, **1 prompt**
- [ ] One stock tool returns both markdown **and** structured output (use S1)
- [ ] One college tool returns both markdown **and** structured output (use C1)
- [ ] The news tool returns both markdown **and** structured output (use N2)
- [ ] One resource reads successfully (use R8 or R9)
- [ ] One prompt expands with your arguments interpolated (use P1)
- [ ] One error path returns a readable markdown error (use E2 or E5)

**Step 5 — stop**: `Ctrl+C` in the Inspector terminal.

**Alternative (single-server form):**

```powershell
npx @modelcontextprotocol/inspector python mcp_servers\college_mcp.py
```

Prefer the `--catalog` form: it exercises the same JSON that other MCP clients
consume, so you are testing the real config path.

---

## 10. Programmatic usage

### 10.1 Add a result helper to `registry_demo.py`

`print(result)` on a `CallToolResult` dumps its whole repr — markdown,
structured dict, meta, and `is_error`. Add this helper at the top of
`registry_demo.py` to print just the readable parts:

```python
def show_result(result) -> None:
    """Print a CallToolResult readably: markdown first, then a hint of
    which structured keys are present."""
    text_blocks = [c.text for c in result.content if hasattr(c, "text")]
    if text_blocks:
        print("\n".join(text_blocks))

    if getattr(result, "is_error", False):
        print("\n[result is an error]")
        return

    data = getattr(result, "data", None) or getattr(result, "structured_content", None)
    if data:
        if isinstance(data, dict):
            keys = ", ".join(sorted(data.keys()))
        else:
            keys = type(data).__name__
        print(f"\n_structured_content keys: {keys}_")
```

Then replace each `print(result)` with `show_result(result)`.

### 10.2 Read the two output fields

```python
result = await run_tool(tool_registry, "get_company_info", {"symbol": "TCS"})

print(result.content[0].text)        # markdown block
print(result.structured_content)     # typed JSON dict
print(result.is_error)               # False on success, True on error
```

### 10.3 Custom usage

```python
import asyncio
from mcp_manager import create_tool_registry, close_servers, run_tool

async def main():
    servers = [
        "mcp_servers/indian_stock_market_mcp.py",
        "mcp_servers/college_mcp.py",
    ]
    clients, tools, resources, prompts = await create_tool_registry(servers)
    try:
        print("\n".join(sorted(tools)))               # all 19 tool names
        r = await run_tool(tools, "list_colleges", {"city": "Mumbai", "limit": 5})
        print(r.content[0].text)
    finally:
        await close_servers(clients)

asyncio.run(main())
```

---

## 11. Connect with Ollama / mcphost

With `.venv` activated and `mcphost` installed:

```powershell
mcphost -m ollama:qwen2.5:latest --config "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

`mcphost` reads `mcpServers` from the JSON, spawns the two Python servers, and
exposes their tools to the model. Start with two simple prompts:

```
What is the current value of the NIFTY50 index?
```

and

```
List the top 5 colleges in Mumbai.
```

If `mcphost` reports the servers as unavailable:

1. Confirm `.venv` is active in the same terminal.
2. Confirm `mcp.json` `cwd` points at the repo root.
3. Run `python .\mcp_servers\college_mcp.py` manually from the same terminal
   to confirm no import errors.

---

## 12. Common issues during setup

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python-dotenv could not parse statement starting at line N` | Bad `.env` syntax on line N | See §12.1 |
| `ModuleNotFoundError: logging_setup` | Running from wrong directory or missing `sys.path` block | Run from repo root; the `_SCRIPT.parent.parent` block must sit above the `from logging_setup import get_logger` line |
| `ModuleNotFoundError: model.college_models` (or stock) | `model/` file missing | Verify §1 — all five files must exist |
| `Invalid JSON: trailing characters` when connecting | A logger writes to stdout | Confirm `logging_setup.py` console handler uses `sys.stderr` |
| `ConnectionClosedError` when connecting the college server | Child crashed at import | Run `python .\mcp_servers\college_mcp.py` **directly** — see §7.1 |
| `NameError: name 'json' is not defined` | Missing import in stock server | Add `import json` at the top |
| `RuntimeError: INDEX_TICKERS in .env is not valid JSON` | `.env` value malformed | Re-copy the one-line block from §5.2 |
| `Tool result contains a non-finite float (nan) at $.price` | `yfinance` returned NaN | Stock server's `_finite()` already guards this; if you add a new tool, use `_finite()` on every numeric from yfinance |
| `Unknown index 'NIFTYIT'` | Your custom `INDEX_TICKERS` doesn't include it | Add the alias to the JSON, or use the raw ticker `^CNXIT` |
| `sqlite3.OperationalError: unable to open database file` | `COLLEGE_DB_PATH` relative and CWD is wrong | Set `"cwd"` in `mcp.json`, or set `COLLEGE_DB_PATH` to an absolute path in `.env` |
| `Failed to parse JSONRPC message from server` | Something wrote non-JSON to stdout | Only logger config can cause this — verify stderr in `logging_setup.py` |
| Inspector shows `Disconnected` | System Python used | Activate `.venv` before launching Inspector |
| Tool list empty after connecting | Server failed mid-startup | Run `python mcp_servers/college_cpm.py` manually — you'll see the real traceback |
| `yfinance` returns empty DataFrame | Market closed / bad ticker / throttled | Verify with `get_stock_history`; retry later |
| Prompts count is 2, not 14 | `prompt_registry[resource.name]` bug in manager | See §12.2 |

### 12.1 Fixing `python-dotenv could not parse statement`

The warning means dotenv hit a line it cannot parse. Three common causes:

1. **Unclosed quote** on a line (`KEY="abc` with no closing `"`). Everything
   after it fails.
2. **Non-`KEY=value` syntax** — Python literals, JSON blocks with brackets,
   `export KEY=value`, `KEY: value`, `KEY = value` with spaces around `=`.
3. **Encoding** — UTF-16 (Notepad's "Unicode" option) or UTF-8 with BOM.

To fix, from the repo root:

```powershell
Format-Hex -Path .\.env -Count 4
```

- Starts with `FF FE` or `FE FF` → UTF-16 → re-save as UTF-8.
- Starts with `EF BB BF` → UTF-8 with BOM → re-save as UTF-8 **without BOM**.

Then print numbered lines to find the broken one:

```powershell
Get-Content .\.env | ForEach-Object -Begin {$i=1} -Process { "{0,3}: [{1}]" -f $i, $_; $i++ }
```

Fix the line, re-run the verification in §5.3, and the warnings should be gone.

### 12.2 Prompts collapsed to 2 entries

If §8.1 shows only **2 prompts** (named after resources such as
`sample_symbols` and `all_colleges` —
resource names instead of prompt names), the manager is storing prompts under
the wrong key. Check `mcp_manager.py`:

```python
prompts = await discover_prompts(client)
for prompt in prompts:
    prompt_registry[prompt.name] = { ... }   # must be prompt.name
```

and the demo reads the singular keys:

```python
r = entry["resource"]   # ← matches manager's "resource": resource
p = entry["prompt"]     # ← matches manager's "prompt": prompt
```

If the manager still uses `prompt_registry[resource.name]` (leftover from the
resource loop) or the keys don't match between manager and demo, prompts
collapse or raise `KeyError`. Fix both at once.

---

## 13. Updating your environment later

Whenever you pull changes to the repo:

```powershell
# from repo root, venv activated
python -m pip install -r requirements.txt        # if requirements changed
python Database-setup\load_and_query.py --load   # if CSVs changed
python .\registry_demo.py                        # quick smoke test
```

If you change `.env`, restart the servers (or the MCP client) — child
processes inherit environment variables at spawn time and will not pick up
edits to a running process.

---

## 14. Verification checklist

Print and tick off each box:

- [ ] Python 3.10+ verified; `(Get-Command python).Source` points inside `.venv`
- [ ] `pip install -r requirements.txt` succeeded; `Deps OK` printed
- [ ] `college_db/college_university.db` exists and is non-empty
- [ ] All key server and model files in §1 verified (`Test-Path` all `True`)
- [ ] `.env` in repo root, UTF-8, no parse warnings
- [ ] `data/news_feeds.json` exists and contains valid country/feed mappings
- [ ] `mcp.json` `cwd` values match your actual repo path
- [ ] `python .\mcp_servers\college_mcp.py` starts with no traceback
- [ ] `python .\mcp_servers\indian_stock_market_mcp.py` starts with no traceback
- [ ] `python .\mcp_servers\india_pincode_directory_mcp.py` starts with no traceback
- [ ] `python .\mcp_servers\news_pulse_mcp.py` starts with no traceback
- [ ] `python .\registry_demo.py` prints **19 tools, 24 resources, 14 prompts**
- [ ] Both tool results in the demo print **markdown + `_structured_content keys:`**
- [ ] MCP Inspector connects to all four servers and lists their tools
- [ ] One stock tool call populates **both** Results and Structured Output (S1)
- [ ] One college tool call populates **both** Results and Structured Output (C1)
- [ ] The news tool call populates **both** Results and Structured Output (N2)
- [ ] One error path returns markdown, not a crash (E2 or E5)

Once every box is ticked, the installation is complete.

---

## 15. Uninstall / reset

```powershell
# Stop Inspector / mcphost first (Ctrl+C).

# Deactivate the venv, then remove the folder
deactivate
Remove-Item -Recurse -Force .\.venv

# Optional: remove generated data
Remove-Item -Recurse -Force .\college_db

# Optional: remove logs
Remove-Item -Recurse -Force .\logs
```

The repository source, `requirements.txt`, `mcp_servers/`, `model/`, and
`Database-setup/` stay intact — a fresh setup starts from §2.