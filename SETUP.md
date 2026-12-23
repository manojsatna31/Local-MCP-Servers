# SETUP — From Zero to a Working MCP Server Pair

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

**Verify:** you are inside the repository root.

```powershell
Test-Path .\mcp_servers\college_mcp.py   # → True
Test-Path .\mcp_servers\indian_stock_market_mcp.py  # → True
```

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

Also confirm the interpreter that `python` resolves to is inside `.venv`:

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
python -c "import fastmcp, aiosqlite, yfinance, pydantic, dotenv; print('Deps OK')"
```

You should see `Deps OK`.

> Do **not** run `pip freeze > requirements.txt` — it would overwrite pinned
> versions with machine-specific packages.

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

If you want to sanity-check the schema:

```powershell
python -c "import sqlite3; c=sqlite3.connect('college_db/college_university.db'); print([r[0] for r in c.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")])"
```

Expected: `['colleges', 'students', 'faculty', 'staff', 'departments', 'student_fees', 'college_exams', 'university_results', …]`.

---

## 5. Configure `.env`

Create `.env` in the **repository root** if it does not exist.

```dotenv
LOG_LEVEL=INFO
LOG_FILE=logs/mcp-servers.log
COLLEGE_DB_PATH=college_db/college_university.db
COLLEGE_MAX_ROWS=200
INDEX_TICKERS='{"NIFTY50":"^NSEI","NIFTY_50":"^NSEI","NIFTY":"^NSEI","BANKNIFTY":"^NSEBANK","BANK_NIFTY":"^NSEBANK","NIFTYMIDCAP50":"^NSEMDCP50","NIFTY_MIDCAP_50":"^NSEMDCP50","NIFTYIT":"^CNXIT","NIFTY_IT":"^CNXIT","NIFTYAUTO":"^CNXAUTO","NIFTY_AUTO":"^CNXAUTO","NIFTYPHARMA":"^CNXPHARMA","NIFTY_PHARMA":"^CNXPHARMA","NIFTYFMCG":"^CNXFMCG","NIFTY_FMCG":"^CNXFMCG","NIFTYMETAL":"^CNXMETAL","NIFTY_METAL":"^CNXMETAL","NIFTYENERGY":"^CNXENERGY","NIFTY_ENERGY":"^CNXENERGY","NIFTYFIN":"^CNXFIN","NIFTY_FIN":"^CNXFIN","NIFTY100":"^CNX100","NIFTY_100":"^CNX100","NIFTY500":"^CNX500","NIFTY_500":"^CNX500","INDIAVIX":"^INDIAVIX","INDIA_VIX":"^INDIAVIX"}'
```

---

## 6. Configure `mcp_servers/mcp.json`

This file is consumed by MCP Inspector, `mcphost`, and any compatible client.
Replace the two `cwd` values with **your** absolute repo path.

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

## 7. Smoke-test the servers

Before touching Inspector, run each server **directly** to catch import and
config errors on the terminal:

```powershell
python .\mcp_servers\college_mcp.py
```

**Expected:** the process starts and *waits* (it does not print anything to
stdout — that is correct for stdio MCP). Any Python traceback you see here is
the real bug; fix it before moving on. Press `Ctrl+C` to stop.

```powershell
python .\mcp_servers\indian_stock_market_mcp.py
```

---

## 8. Run the end-to-end demo

```powershell
python .\registry_demo.py
```

**Expected output:**

```
Connected to: mcp_servers/indian_stock_market_mcp.py
Connected to: mcp_servers/college_mcp.py

Available Tools
----------------
<16 tool names, including get_company_info, fee_defaulters, ...>

Tool Result:
...company info for TCS...

Tool Result:
...list of students with outstanding fees...
```

If the tools print but the results are empty:

- **Stock side empty** → check internet and ticker validity. `get_company_info`
  for `TCS` on `NSE` works reliably.
- **College side empty** → `fee_defaulters` filters on
  `payment_status IN ('Partial','Pending')` and
  `outstanding_pending_fee >= min_outstanding`. Try `min_outstanding=0` first.
  If still empty, the DB may not be loaded — revisit §4.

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

**Step 3 — connect and inspect:**

1. Both `college-info` and `indian-stock` appear in **Servers**.
2. Click each → status becomes **Connected**.
3. Open **Tools** → 9 college tools + 7 stock tools.
4. Call a simple tool:
    - `list_tables` with `{}` → returns table names.
    - `get_index` with `{"index_name":"NIFTY50"}` → returns index value.

**Step 4 — stop**: `Ctrl+C` in the Inspector terminal.

**Alternative (single-server form):**

```powershell
npx @modelcontextprotocol/inspector python mcp_servers\college_mcp.py
```

Prefer the `--catalog` form: it exercises the same JSON that other MCP clients
consume, so you are testing the real config path.

---

## 10. Connect with Ollama / mcphost

With `.venv` activated and `mcphost` installed:

```powershell
mcphost -m ollama:qwen2.5:latest --config "D:\Tech-Work\AI-Tech\Local-MCP-Severs\mcp_servers\mcp.json"
```

`mcphost` reads `mcpServers` from the JSON, spawns the two Python servers, and
exposes their tools to the model. Start with a simple prompt:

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

## 11. Verification checklist

Print and tick off each box:

- [ ] Python 3.10+ verified; `(Get-Command python).Source` points inside `.venv`
- [ ] `pip install -r requirements.txt` succeeded; `Deps OK` printed
- [ ] `college_db/college_university.db` exists and is non-empty
- [ ] `.env` in repo root, UTF-8, no parse warnings
- [ ] `mcp.json` `cwd` values match your actual repo path
- [ ] `python .\mcp_servers\college_mcp.py` starts with no traceback
- [ ] `python .\mcp_servers\indian_stock_market_mcp.py` starts with no traceback
- [ ] `python .\registry_demo.py` prints all 16 tool names + two results
- [ ] MCP Inspector connects to both servers and lists their tools
- [ ] A tool call (any) returns data, not an error

Once every box is ticked, the installation is complete.

---

## 12. Common issues during setup

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python-dotenv could not parse statement starting at line N` | Bad `.env` syntax on line N | See §12.1 |
| `ModuleNotFoundError: logging_setup` | Running from wrong directory or missing `sys.path` block | Run from repo root; the `_SCRIPT.parent.parent` block must sit above the `from logging_setup import get_logger` line in both servers |
| `Invalid JSON: trailing characters` when connecting | A logger writes to stdout | Confirm `logging_setup.py` console handler uses `sys.stderr` |
| `NameError: name 'json' is not defined` | Missing import in stock server | Add `import json` at the top |
| `RuntimeError: INDEX_TICKERS in .env is not valid JSON` | `.env` value malformed | Re-copy the one-line block from §5.2 |
| `Unknown index 'NIFTYIT'` | Your custom `INDEX_TICKERS` doesn't include it | Add the alias to the JSON, or use the raw ticker `^CNXIT` |
| `sqlite3.OperationalError: unable to open database file` | `COLLEGE_DB_PATH` relative and CWD is wrong | Set `"cwd"` in `mcp.json`, or set `COLLEGE_DB_PATH` to an absolute path in `.env` |
| `Failed to parse JSONRPC message from server` | Something wrote non-JSON to stdout | Only logger config can cause this — verify stderr in `logging_setup.py` |
| Inspector shows `Disconnected` | System Python used | Activate `.venv` before launching Inspector |
| Tool list empty after connecting | Server failed mid-startup | Run `python mcp_servers/college_mcp.py` manually — you'll see the real traceback |
| `yfinance` returns empty DataFrame | Market closed / bad ticker / throttled | Verify with `get_stock_history`; retry later |


---

## 12. Updating your environment later

Whenever you pull changes to the repo:

```powershell
# from repo root, venv activated
python -m pip install -r requirements.txt   # if requirements changed
python Database-setup\load_and_query.py --load   # if CSVs changed
python .\registry_demo.py                        # quick smoke test
```

If you change `.env`, restart the servers (or the MCP client) — child
processes inherit environment variables at spawn time and will not pick up
edits to a running process.

---

## 14. Uninstall / reset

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

The repository source, `requirements.txt`, `mcp_servers/`, and
`Database-setup/` stay intact — a fresh setup starts from §2.