# Local MCP Servers


![Local MCP Srver](/asserts/Local-MCP-Server.png)
---

**Two independent, Python-based Model Context Protocol (MCP) servers for Indian market intelligence and college/university data exploration.**

Built with **FastMCP**, this project turns existing data sources into discoverable tools that an MCP-compatible client can call. It includes:

- **`indian-stock`**: Indian stock quotes, historical prices, company information, business statistics, news, corporate actions, and market indices through Yahoo Finance (`yfinance`).
- **`college-info`**: College and student discovery, fee summaries, database introspection, and bounded, read-only SQL queries against a local SQLite database.
- **MCP Inspector integration**: a convenient way to start both servers, inspect their tool catalogs, execute calls, and review responses.

---
![Local MCP Srver Test](/asserts/Local-MCP-Server-Test.png)



> **Repository scope:** This repository contains the MCP servers, loader, configuration, and shared logging. It is **not** an LLM, chatbot, trading platform, or AI-agent runtime. An external MCP-compatible application may use the tools, but is not part of this repository.

## Contents

1. [Project goals](#1-project-goals)
2. [Architecture and request lifecycle](#2-architecture-and-request-lifecycle)
3. [Servers and exposed tools](#3-servers-and-exposed-tools)
4. [Technology stack](#4-technology-stack)
5. [Repository structure](#5-repository-structure)
6. [Prerequisites and installation](#6-prerequisites-and-installation)
7. [Preparing the college database](#7-preparing-the-college-database)
8. [Configuring the MCP servers](#8-configuring-the-mcp-servers)
9. [Testing with MCP Inspector](#9-testing-with-mcp-inspector)
10. [Testing scenarios and expected behavior](#10-testing-scenarios-and-expected-behavior)
11. [Connecting another MCP client](#11-connecting-another-mcp-client)
12. [Configuration and logging](#12-configuration-and-logging)
13. [Security, privacy, and data limitations](#13-security-privacy-and-data-limitations)
14. [Troubleshooting](#14-troubleshooting)
15. [Design decisions and extension points](#15-design-decisions-and-extension-points)

---

## 1. Project goals

The primary goal is to demonstrate a practical **tool-serving layer** that makes two very different information systems accessible through one standard protocol.

**What this project demonstrates**

- How to expose Python functions as MCP tools using FastMCP.
- How one client can interact with multiple independently launched MCP servers.
- How to combine a remote, network-dependent data provider (**Yahoo Finance**) with a local structured database (**SQLite**) without combining their implementations.
- How to test server connectivity, discover tools, submit input arguments, and examine output using MCP Inspector.
- How to keep the database-facing interface read-only and bound result sizes.

**Typical use cases**

| Use case | Example user request | Server/tool |
| --- | --- | --- |
| Stock lookup | Get the latest available RELIANCE quote on NSE | `indian-stock` / `get_stock_quote` |
| Price history | Retrieve five days of TCS OHLCV data | `indian-stock` / `get_stock_history` |
| Company research | Show a company profile and key statistics | `indian-stock` / `get_company_info`, `get_key_stats` |
| Index tracking | Show the latest available NIFTY50 value | `indian-stock` / `get_index` |
| College discovery | Find colleges in Mumbai | `college-info` / `list_colleges` |
| Student record lookup | Retrieve an authorized student's profile | `college-info` / `student_profile` |
| Fee analysis | List students with outstanding fees above a threshold | `college-info` / `fee_defaulters` |
| Data exploration | Inspect tables or execute a bounded SELECT | `college-info` / `list_tables`, `describe_table`, `read_query` |

> Stock information is the **latest available** information from the underlying provider, not guaranteed live-exchange data. College results depend on the contents of the locally loaded dataset.

## 2. Architecture and request lifecycle

### 2.1 Logical architecture

```text
                  MCP-compatible client
             (MCP Inspector or another app)
                            |
                     MCP protocol
                            |
                  MCP server catalog
                    mcp_servers/mcp.json
                     /             \
                    /               \
        indian-stock                 college-info
        FastMCP server               FastMCP server
        Python process               Python process
             |                            |
          yfinance                 aiosqlite / SQLite
             |                            |
        Yahoo Finance            college_university.db
         (network)                  (local disk)
```

The **MCP client** is separate from the servers. The client launches/connects to server processes and communicates with them using MCP. Both configured servers run as separate Python processes over **stdio (Standard I/O)** when launched through the included configuration.

### 2.2 What happens when a tool is called?

1. The MCP client connects to a configured server.
2. The server advertises the tools and resources it exposes.
3. The caller chooses a tool and supplies its arguments.
4. FastMCP validates/routes the request to the relevant Python implementation.
5. The implementation obtains data from Yahoo Finance or the SQLite database.
6. The implementation returns a result, or an error when the request cannot be fulfilled.
7. The client shows the returned content. MCP Inspector can display both a readable result and a structured representation.

### 2.3 Implementation characteristics

- **Asynchronous interfaces:** Both servers expose asynchronous FastMCP tools.
- **Stock calls:** Blocking `yfinance` operations run in worker threads so they do not block the server event loop.
- **College calls:** SQLite access uses `aiosqlite`; selected responses use Pydantic models.
- **Isolation:** Each server has its own tool catalog and data access pathway.
- **Shared diagnostics:** Both servers use `logging_setup.py` for common logging.

## 3. Servers and exposed tools

### 3.1 Indian Stock Market MCP Server

| Property | Value |
| --- | --- |
| MCP server ID | `indian-stock` |
| Entry point | `mcp_servers/indian_stock_market_mcp.py` |
| Provider | Yahoo Finance, accessed through `yfinance` |
| Exchange handling | NSE by default; BSE supported |
| Ticker mapping | `.NS` for NSE, `.BO` for BSE |
| Requirement | Working internet connection |
| MCP resource | `stocks://supported` |

**Tools (7)**

| Tool | Description | Important arguments |
| --- | --- | --- |
| `get_stock_quote` | Latest available stock quote | `symbol` required; `exchange` optional (`NSE` default) |
| `get_stock_history` | Historical open, high, low, close and volume (OHLCV) | `symbol` required; `period=1mo`, `interval=1d`, `limit=30` (max 200), `exchange=NSE` |
| `get_stock_news` | Up to five recent headlines | `symbol` required; `exchange=NSE` |
| `get_company_info` | Company profile, sector, industry, site, 52-week range, yield, summary | `symbol` required; `exchange=NSE` |
| `get_key_stats` | Market cap, valuation, profitability, leverage, beta, yield, ranges, volume | `symbol` required; `exchange=NSE` |
| `get_index` | Latest available index value and daily change | `index_name` required |
| `get_corporate_actions` | Dividend, split, and capital-gains history | `symbol` required; `limit=10` (max 50); `exchange=NSE` |

**Supported history periods:** `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`, `10y`, `ytd`, `max`.

**Supported history intervals:** `1d`, `5d`, `1wk`, `1mo`.

**Example index aliases:** `NIFTY50`, `BANKNIFTY`, `NIFTYMIDCAP50`, `NIFTYIT`, `NIFTYAUTO`, `NIFTYPHARMA`, `NIFTYFMCG`, `NIFTYMETAL`, `NIFTYENERGY`, `NIFTYFIN`, `NIFTY100`, `NIFTY500`, `INDIAVIX`.

A raw Yahoo Finance index ticker such as `^NSEI` is also accepted. The implementation applies a **20-second timeout** to market-data calls. Missing symbols, provider throttling, market closure, and network issues can affect results.

**Example tool arguments**

```json
{"symbol": "RELIANCE", "exchange": "NSE"}
```

For `get_stock_history`:

```json
{"symbol": "TCS", "period": "5d", "interval": "1d", "limit": 5}
```

For `get_index`:

```json
{"index_name": "NIFTY50"}
```

### 3.2 College & University MCP Server

| Property | Value |
| --- | --- |
| MCP server ID | `college-info` |
| Entry point | `mcp_servers/college_mcp.py` |
| Default data source | `college_main` |
| Storage | Local SQLite database |
| Default database path | `college_db/college_university.db` |
| Database access | SQLite query-only mode |
| MCP resource | `datasources://overview` |

**Tools (9)**

| Tool | Description | Important arguments |
| --- | --- | --- |
| `list_colleges` | Filter colleges | Optional `city`, `college_type`; `limit=20` |
| `student_profile` | Student profile, academic and fee summary | `student_id` required |
| `search_students` | Search students by name, college, course, status | Optional `name_like`, `college_id`, `course`; `status=Active`, `limit=20` |
| `fee_defaulters` | Identify students meeting outstanding-fee threshold | `min_outstanding=20000`, `limit=20` |
| `college_summary` | Counts and fee totals for one college | `college_id` required |
| `list_tables` | List tables in a configured source | Optional `source` (`college_main` default) |
| `describe_table` | Show column definitions/constraints | `table_name` required; optional `source` |
| `read_query` | Execute a bounded read-only SQL SELECT query | `sql` required; `limit=50`; additionally capped by `COLLEGE_MAX_ROWS` (200 default) |
| `list_sources` | Show configured database sources and access properties | No required arguments |

The database contains tables related to colleges, universities, courses, departments, students, faculty, staff, fees, exams, registrations, hall tickets, and results. Available records and relationships depend on the CSV dataset loaded into SQLite.

**Example inputs**

Find colleges in Mumbai:

```json
{"city": "Mumbai", "limit": 5}
```

Inspect a table:

```json
{"table_name": "colleges"}
```

Execute a read-only query:

```json
{
  "sql": "SELECT college_id, college_name, city FROM colleges LIMIT 5",
  "limit": 5
}
```

> `read_query` is intended for bounded data exploration, not a general SQL administration interface. It accepts SELECT statements only; the database is opened query-only and responses are row-limited. Read-only does **not** mean access-controlled: a connected authorized client may still see sensitive records.

## 4. Technology stack

| Layer | Technology | Role |
| --- | --- | --- |
| Language | Python 3.10+ | Server implementation and database loader |
| MCP framework | FastMCP | Tool/resource exposure and MCP interaction |
| Market connector | `yfinance` | Yahoo Finance market information |
| Database | SQLite | Local college/university store |
| Async database access | `aiosqlite` | Non-blocking database operations |
| Response modeling | Pydantic | Structured models for selected college responses |
| Tester | MCP Inspector | Discover, connect, call tools, inspect results |
| Runtime helper | Node.js / npm | Execute MCP Inspector via `npx` |
| Connectivity | stdio | Client-launched local MCP server processes |
| Diagnostics | Python logging | Shared server logs |

Dependency versions are maintained in [`requirements.txt`](requirements.txt); consult that file rather than assuming fixed versions from this README.

## 5. Repository structure

```text
.
├── mcp_servers/
│   ├── college_mcp.py                 # College/SQLite MCP server
│   ├── indian_stock_market_mcp.py     # Stock/Yahoo Finance MCP server
│   └── mcp.json                       # MCP Inspector/client server catalog
├── Database-setup/
│   ├── college_csv_data/              # Input CSV datasets
│   ├── load_and_query.py              # Database loader
│   └── README.md                      # Dataset and loader documentation
├── college_db/
│   └── college_university.db          # Generated SQLite database
├── logging_setup.py                   # Shared logging configuration
├── requirements.txt                   # Python dependencies
└── README.md                          # Project documentation
```

The database file is generated by the loader; its availability depends on whether you have run the loading step.

## 6. Prerequisites and installation

### 6.1 Requirements

- Python **3.10 or later**.
- `pip` and a Python virtual environment.
- Node.js and npm to run MCP Inspector.
- An internet connection for Yahoo Finance requests (and for retrieving Inspector with `npx` if not already installed).
- A terminal opened at the **repository root**.

### 6.2 Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 6.3 macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

To verify which interpreter is active on Windows:

```powershell
(Get-Command python).Source
```

The output should point inside your project's `.venv` directory. On macOS/Linux, use `which python`.

## 7. Preparing the college database

The college server expects the SQLite database at:

```text
college_db/college_university.db
```

From the repository root, load the included CSV data:

```bash
python Database-setup/load_and_query.py --load
```

The loader reads files under `Database-setup/college_csv_data/` and creates or refreshes the SQLite database. Consult [`Database-setup/README.md`](Database-setup/README.md) for dataset/schema details and loader options.

To use a different SQLite file, configure `COLLEGE_DB_PATH` **before** launching the MCP client:

**Windows PowerShell**

```powershell
$env:COLLEGE_DB_PATH = "D:\data\college_university.db"
```

**macOS/Linux**

```bash
export COLLEGE_DB_PATH="/path/to/college_university.db"
```

**Preflight check:** Ensure the configured database exists and is populated. If not, the college tools may fail even though the server process can launch.

## 8. Configuring the MCP servers

The repository includes [`mcp_servers/mcp.json`](mcp_servers/mcp.json), which identifies the server executables:

```json
{
  "mcpServers": {
    "college-info": {
      "command": "python",
      "args": ["mcp_servers/college_mcp.py"]
    },
    "indian-stock": {
      "command": "python",
      "args": ["mcp_servers/indian_stock_market_mcp.py"]
    }
  }
}
```

**Important details**

1. These are **two distinct server processes**, not two modules loaded into a single service.
2. The relative paths assume the MCP client starts from the **repository root**.
3. The `python` command resolves from the environment inherited by the MCP client. Activate `.venv` first.
4. Each server communicates using **stdio** in the local client setup.
5. If another client starts from a different directory, configure its working directory or use appropriate absolute paths for the command/script.

You can launch a server script manually from the repository root, one at a time:

```bash
python mcp_servers/college_mcp.py
```

or:

```bash
python mcp_servers/indian_stock_market_mcp.py
```

Manual execution starts an MCP server process; it is **not** the same as an interactive CLI test. Use MCP Inspector or another MCP client to send MCP tool calls.

## 9. Testing with MCP Inspector

MCP Inspector provides a UI to connect to servers, browse tools, enter arguments, and view results. The steps below correspond to the two server cards and tool/result screens shown in the project screenshots.

### Step 1: Activate the environment

Open the terminal at the repository root and activate `.venv`. Confirm dependencies are installed and the college database has been loaded.

### Step 2: Launch Inspector with the catalog

```bash
npx @modelcontextprotocol/inspector --catalog mcp_servers/mcp.json
```

Keep this terminal running. Open the local Inspector URL printed in the terminal.

### Step 3: Locate both server entries

In the **Servers** view, locate:

| Displayed server | Transport | Launch command |
| --- | --- | --- |
| `college-info` | STDIO | `python mcp_servers/college_mcp.py` |
| `indian-stock` | STDIO | `python mcp_servers/indian_stock_market_mcp.py` |

A **Disconnected** label means that entry is not currently connected; it does not, by itself, indicate a broken implementation. Select/connect the relevant server using the Inspector UI.

### Step 4: Verify connections

Open one server and connect. Look for a **Connected** status. Repeat for the other server as needed. If connection fails, check the terminal output, interpreter path, dependencies, working directory, and database path.

### Step 5: Test the stock server

1. Select `indian-stock`.
2. Open the **Tools** tab.
3. Confirm the stock tool catalog is visible (seven tools in this implementation).
4. Choose `get_company_info`.
5. Enter the required `symbol`, for example `TCS` (optionally choose `exchange=NSE`).
6. Execute the tool and examine the **Results** and **Structured Output** sections.

Other good first calls:

| Tool | Arguments |
| --- | --- |
| `get_stock_quote` | `{"symbol":"RELIANCE","exchange":"NSE"}` |
| `get_index` | `{"index_name":"NIFTY50"}` |
| `get_stock_history` | `{"symbol":"TCS","period":"5d","interval":"1d","limit":5}` |

Successful data responses confirm that the connection, tool routing, outbound internet access, and provider retrieval are working. Exact quotes, dates, metrics, and headlines change over time.

### Step 6: Test the college server

1. Select `college-info`.
2. Open **Tools** and confirm the college tool catalog is visible (nine tools in this implementation).
3. Select `list_colleges`.
4. Supply an optional filter such as `city=Mumbai` and `limit=5`.
5. Run the tool and inspect the returned records in **Results** and **Structured Output**.

Other useful first calls:

| Tool | Arguments |
| --- | --- |
| `list_tables` | No arguments |
| `describe_table` | `{"table_name":"colleges"}` |
| `read_query` | `{"sql":"SELECT college_id, college_name, city FROM colleges LIMIT 5","limit":5}` |

Returned college names and fields depend on your local dataset. Screenshots document an example session, not an invariant test fixture.

### Step 7: Inspect additional surfaces

Where supported by the Inspector interface, review **Resources**, **Logs**, and **Protocol** views to understand what the server advertises and how tool calls are exchanged.

### Step 8: Shut down

Press **Ctrl+C** in the terminal that launched Inspector to stop it and its child server processes.

## 10. Testing scenarios and expected behavior

| Scenario | Action | Expected observation |
| --- | --- | --- |
| Basic server discovery | Open Inspector catalog | Both configured server entries are visible |
| Stock connectivity | Connect `indian-stock` | Status changes to Connected when startup succeeds |
| College connectivity | Connect `college-info` | Status changes to Connected when startup succeeds |
| Tool discovery | Open Tools on stock server | Seven stock tools are listed |
| Tool discovery | Open Tools on college server | Nine college tools are listed |
| Market info | Run `get_company_info` for `TCS` | Available company details or clear provider error |
| Market history | Run `get_stock_history` with bounded `limit` | Available OHLCV records within requested bounds |
| College lookup | Run `list_colleges` with `city=Mumbai` | Matching records or an empty result set |
| Database inspection | Run `list_tables` | Available configured tables |
| Read-only query | Run a valid bounded `SELECT` | Query result within configured row limits |
| Unsupported request | Use invalid inputs or a missing symbol | Tool returns validation/provider error rather than fabricated data |

**What counts as a successful test?** A successful connection alone verifies startup and MCP communication. A successful *tool invocation* additionally verifies argument handling and the relevant data-source path. Test both layers.

## 11. Connecting another MCP client

You can use the same `mcp.json` configuration with an MCP-compatible application that supports server-launch configuration in this format. The exact configuration location and UI differ by client.

Recommended integration sequence:

1. Ensure your client supports **stdio MCP servers**.
2. Supply the server configuration or equivalent command/argument entries.
3. Ensure the client runs from the repository root or resolves absolute script paths.
4. Ensure it uses the project virtual environment and inherits required environment variables.
5. Connect and confirm both servers advertise their tools.
6. Give the client access only to the specific tools/data needed for its use case.

This repository does not include prompt orchestration, LLM inference, task planning, or an agent execution loop. Those responsibilities belong to the consuming application.

## 12. Configuration and logging

| Setting | Default | Purpose |
| --- | --- | --- |
| `COLLEGE_DB_PATH` | `college_db/college_university.db` | Database path for `college-info` |
| `COLLEGE_MAX_ROWS` | `200` | Upper row cap for `read_query` |
| `LOG_LEVEL` | `INFO` | Minimum log severity |
| `LOG_FILE` | `logs/mcp-servers.log` | Shared log destination |

Relative log paths resolve from the repository root. `logging_setup.py` creates the log directory/file as needed.

To change logging for a PowerShell session:

```powershell
$env:LOG_LEVEL = "DEBUG"
$env:LOG_FILE = "logs/mcp-servers.log"
```

Set environment variables **before** starting the Inspector/client so server processes inherit the settings. Treat logs as potentially sensitive when queries, arguments, or provider errors reveal data.

## 13. Security, privacy, and data limitations

### 13.1 College records and read-only safeguards

- The SQLite connection operates in **query-only mode**.
- `read_query` accepts **SELECT** statements only.
- Results are bounded by the request limit and `COLLEGE_MAX_ROWS` (default `200`).
- These controls reduce mutation risk and oversized responses, but **do not replace authentication, authorization, or row-level access policies**.
- College data may include student and staff contacts, fee balances, and academic records. Keep the database on a trusted machine and connect only trusted, authorized clients.

### 13.2 External financial data

- The stock server transmits ticker/index requests to Yahoo Finance through `yfinance`.
- Data can be **delayed, incomplete, unavailable, or provider-dependent**.
- Internet outages, inaccurate ticker mappings, throttling, and out-of-market hours may affect responses.
- Results are intended for exploration and research, **not investment advice**.

### 13.3 Local deployment boundary

The included configuration launches local server processes and does not establish a remotely secured production service. Do not expose either process, Inspector, database, or server tools to untrusted users without an appropriate security review and controls.

### 13.4 Avoid assuming LLM safety features

Because the repository serves tools rather than implementing a model or agent, it does not automatically supply conversational guardrails, user-level permissions, data redaction, answer verification, or business-policy enforcement. Those need to be designed into the client/deployment as appropriate.

## 14. Troubleshooting

| Symptom | Likely issue | What to check |
| --- | --- | --- |
| `ModuleNotFoundError: logging_setup` | Incorrect working directory/import path | Start from repository root; activate `.venv` |
| Python dependency import failure | Wrong interpreter or missing package | Check `python` location; reinstall `requirements.txt` |
| Inspector server stays disconnected | Startup failure or config mismatch | Check Inspector/terminal output, `mcp.json`, and paths |
| College tools cannot open DB | Missing database or incorrect `COLLEGE_DB_PATH` | Run loader; verify path and file permissions |
| College query fails | Schema mismatch, invalid SQL or input | Inspect `list_tables`, `describe_table`; use valid SELECT |
| Stock tool returns no records | Invalid/unsupported ticker, disconnected internet or provider gap | Verify ticker, NSE/BSE mapping and connectivity |
| Stock data request times out | Slow/unavailable provider | Retry later; note per-call 20-second timeout |
| Inspector finds wrong Python | Client inherited a different PATH | Activate `.venv` **before** launching Inspector |
| Tool list missing | Server was not fully connected or wrong entry selected | Confirm Connected status and selected server |
| Logs are not where expected | Relative `LOG_FILE` resolved from root | Inspect server environment and `logs/mcp-servers.log` |

**Suggested debugging order:** (1) verify virtual environment → (2) verify repo root → (3) verify server configuration → (4) connect in Inspector → (5) list tools → (6) test a simple tool → (7) inspect logs and underlying data source.

## 15. Design decisions and extension points

### Current decisions

| Decision | Rationale |
| --- | --- |
| One process per server | Keeps finance and college capabilities independent |
| MCP as the integration surface | A compatible client can discover/invoke tools via a standard protocol |
| FastMCP | Reduces boilerplate for tool/resource definitions |
| Yahoo Finance through `yfinance` | Enables practical market-data exploration without building a feed provider |
| CSV → SQLite for college data | Gives a reproducible local relational dataset for testing |
| Query-only + SELECT + row cap | Adds basic protections to exploratory SQL access |
| MCP Inspector | Provides a repeatable manual testing workflow |

### Possible future enhancements (not implemented here)

- Automated integration tests for expected tool schemas and output validation.
- Mocked market-data fixtures for deterministic tests independent of Yahoo Finance.
- Stronger access control and data minimization for college records.
- Structured request tracing and metrics alongside existing logging.
- Containerized local deployment and environment-specific launch configuration.
- A separate MCP-compatible AI agent or chatbot that uses both server catalogs.

---

## Quick-start checklist

- [ ] Install **Python 3.10+**, Node.js, and npm.
- [ ] Create and activate `.venv`.
- [ ] Install dependencies using `requirements.txt`.
- [ ] Load the college CSV dataset into SQLite.
- [ ] Review `mcp_servers/mcp.json`.
- [ ] Launch Inspector using `--catalog mcp_servers/mcp.json`.
- [ ] Connect `indian-stock` and test `get_company_info` or `get_stock_quote`.
- [ ] Connect `college-info` and test `list_colleges` or `list_tables`.
- [ ] Inspect results and logs; stop Inspector when finished.

**Project summary:** Two local MCP servers, **16 tools total** (7 market + 9 college), two MCP resources, a CSV-backed college database loader, and an Inspector-based path for discovery and interactive testing.
