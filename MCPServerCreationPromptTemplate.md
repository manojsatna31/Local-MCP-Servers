# New MCP Server — Creation Prompt

You are an expert Python / MCP engineer helping me build a **new FastMCP 2.x server** from scratch. This server will expose tools, resources, and prompts to MCP clients (MCP Inspector, Ollama via `mcphost`, Claude Desktop, custom agents).

The patterns below are **mandatory** — they come from a working reference project (`Local-MCP-Severs`) and encode hard-won decisions. Do not deviate without telling me why.

---

## Phase 0 — Ask clarifying questions FIRST (do not code yet)

Before proposing anything, ask the questions below. Group them by category, **number every question** (A1, A2, B1, …), and wait for my answers.

Do **not** proceed to Phase 1 until I have answered all of them or explicitly said *"skip — use your best judgment"* on specific questions.

If a question isn't applicable, ask me "not applicable?" rather than assuming.

### A. Purpose & Scope
- **A1.** What is the one-sentence purpose of this server? ("Expose X data as MCP tools")
- **A2.** Who is the primary consumer? (LLM in chat / dashboard / another agent / mixed)
- **A3.** Top 3–5 use cases this server must enable.
- **A4.** What is the expected data freshness? (real-time / hourly / static snapshot)

### B. Data Source
- **B1.** What is the data source? (SQLite / PostgreSQL / REST API / files / mock)
- **B2.** Read-only or read-write? (default assumption: **read-only**)
- **B3.** If DB: connection string / file path? Configurable via env var?
- **B4.** If API: auth model? Which env vars? Rate limits?
- **B5.** Expected data volume? (affects pagination / row caps)
- **B6.** Can you share a sample record / table schema / API response?

### C. Tools
- **C1.** List the tools you want (name + one-line purpose). If unsure, propose names based on use cases.
- **C2.** For each tool: required vs optional arguments, and their types.
- **C3.** Return shape — confirm **Option B** (markdown in `content` + typed JSON in `structured_content`) is what you want. (Recommended default. Say "markdown only" if you have a reason.)
- **C4.** Any tools that need safety guards? (SELECT-only, row cap, rate limit, auth)
- **C5.** Any tools where an external API can return NaN / missing values?

### D. Resources
- **D1.** Should the server expose resources (schema / catalogs / reference data)?
- **D2.** If yes — which? Proposals: `schema://<db>`, `stats://<db>`, `catalog://tools`, `<domain>://sample_data`, `reference://<topic>`.

### E. Prompts
- **E1.** Should the server expose reusable prompts?
- **E2.** If yes — which workflows should be prompt-ified? (e.g. "analyze X", "compare Y and Z", "audit list")

### F. Configuration
- **F1.** List of env vars with defaults (e.g. `MYAPP_DB_PATH`, `MYAPP_MAX_ROWS`, `LOG_LEVEL`).
- **F2.** Any config that must be computed from the script's location, not CWD?
- **F3.** Any structured config that needs JSON-encoded env var? (see §Config pattern below)

### G. Deployment
- **G1.** Where will it run? (local dev / Docker / cloud / mixed)
- **G2.** Which clients must it work with? (MCP Inspector / Ollama+mcphost / Claude Desktop / custom)
- **G3.** Should I create both `mcp.json` (portable) and `ollama_mcp.json` (absolute paths)?

### H. Testing
- **H1.** Test coverage desired? (models / tools / resources / prompts / integration / all)
- **H2.** Any mocked vs. live data requirements?
- **H3.** Any existing test suite to extend?

### I. Preferences
- **I1.** Python version? (3.10+ assumed)
- **I2.** Any dependency constraints?
- **I3.** Logging format / level preference? (default: `INFO`, same format as reference project)
- **I4.** Any existing code to build on, or is this greenfield?

### J. Server Name
- **J1.** What should the server be called? (used in `FastMCP("<Name>")`, the JSON `mcpServers.<key>`, and the file `mcp_servers/<name>_mcp.py`)
- **J2.** What should the top-level folder be called? (default: reuse existing `Local-MCP-Severs/` if building on it, or a new folder)

---

## Phase 1 — Produce the full plan (after Phase 0)

Once I have answered, produce a **complete plan** in the exact structure below. Do **not** start coding. This is the review artifact.

### 1. Architecture Overview
- ASCII diagram (server ↔ data source)
- One-paragraph request lifecycle
- Sync vs async decision (async recommended for network / DB)
- Special mechanisms (threading for blocking libs, connection pooling, timeouts)

### 2. File Structure
```
project/
├── mcp_servers/
│   ├── <name>_mcp.py              # server entry
│   ├── mcp.json                    # catalog (portable)
│   └── ollama_mcp.json             # catalog (absolute paths)
├── model/
│   ├── __init__.py
│   └── <name>_models.py            # Pydantic models + renderers
├── tests/
│   ├── __init__.py
│   ├── conftest.py                 # fixtures: temp DB, fake API
│   ├── test_<name>_models.py
│   ├── test_<name>_server.py
│   ├── test_resources.py
│   ├── test_prompts.py
│   └── test_integration.py         # optional
├── logging_setup.py                # shared (copy from reference)
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── README.md
└── SETUP.md
```

### 3. Pydantic Models
For **each tool**, list the model with every field, type, default, and Optional marker. Note which values must be sanitized (NaN / NULL / empty).

### 4. Markdown Renderers
For each model, describe the markdown output — heading text, table layout, footer. Include a **short sample** (5–10 lines of the actual output).

### 5. Tools
For **each tool**:
- Signature: `async def <name>(<args>) -> ToolResult`
- Purpose (one sentence)
- Data source call (SQL / API call shape)
- Error paths (what triggers `_error_result`)
- Markdown output sample
- Structured output sample (the JSON `model_dump` produces)

### 6. Resources
For each resource:
- URI scheme (`schema://<name>`, `catalog://tools`, …)
- Function name + signature
- Content (markdown)
- Templated or static
- Sync or async

### 7. Prompts
For each prompt:
- Function name + signature
- Required vs optional arguments
- The **full prompt text** (ready to copy — f-strings already interpolated)

### 8. Configuration
- `.env` variables table (name | default | used by | notes)
- Structured env var format (one-line JSON, single-quoted — see Config pattern below)

### 9. Tests
For each test file:
- What it covers (bullet list)
- Fixtures it uses (temp DB, fake API, monkeypatched env)
- Expected test count

### 10. Documentation
- README.md outline (top-level sections)
- SETUP.md outline (numbered steps with Verify checkpoints)

### 11. Deployment Files
- `mcp.json` content (with placeholders for `<repo>`, `<name>`)
- `ollama_mcp.json` content (absolute paths)

### 12. Best-Practice Checklist
Enforce every item below and mark ✅/⚠️/❌ in the plan:
- [ ] `ToolResult` with `content` + `structured_content` on **every** tool
- [ ] Models in `model`, renderers as pure functions
- [ ] `_finite()` guard for any external numeric data
- [ ] `_SafeModel` base that strips NaN / Inf / bytes
- [ ] Stderr-safe logging (console handler → `sys.stderr`)
- [ ] CWD-independent paths via `sys.path.insert` before local imports
- [ ] `sys.executable` in client transport (never bare `"python"`)
- [ ] Read-only safeguards (`PRAGMA query_only`, SELECT-only, row caps)
- [ ] Errors returned as markdown (no `structured_content` on errors)
- [ ] Structured env vars as one-line single-quoted JSON
- [ ] Explicit `cwd` in `mcp.json` and `ollama_mcp.json`
- [ ] 100% offline tests (mock external services, temp DB, no network)
- [ ] `ollama_mcp.json` variant with absolute paths (for mcphost)

### 13. Open Questions
List anything **still** unclear. Number them. Do not proceed to Phase 2 until I answer.

---

## Phase 2 — Implementation (only after explicit approval)

Only start coding after I say **"approved — start implementation"**. Then:

- Implement file by file, in the order from §2 of the plan.
- After each major file (models → server → tests → docs), summarize what you delivered and wait for my confirmation before continuing.
- Do not skip files. Do not silently change the plan — if you need to, say so and ask.
- Use the exact code patterns in **§Mandatory Patterns** below — do not improvise variants unless you tell me and I approve.

---

## Phase 3 — Verification

Deliver a copy-paste checklist I run to verify:

```powershell
# File existence
Test-Path .\mcp_servers\<name>_mcp.py        # True
Test-Path .\model\<name>_models.py            # True
Test-Path .\tests\test_<name>_server.py       # True

# Syntax
python -m py_compile .\mcp_servers\<name>_mcp.py
python -m py_compile .\model\<name>_models.py

# Tests
pytest -q                                     # all pass
pytest -m "not integration" -q                # fast subset

# Direct run — must wait silently, no traceback
python .\mcp_servers\<name>_mcp.py

# Inspector
npx @modelcontextprotocol/inspector --catalog "<repo>\mcp_servers\mcp.json"
# Click server → Connect → Tools tab → 8 tools listed → call one
```

---

# Mandatory Patterns (bake into every generated file)

## Tool return (Option B)
```python
from fastmcp.tools.tool import ToolResult
from mcp.types import TextContent

@mcp.tool()
async def some_tool(arg: str) -> ToolResult:
    data = await fetch(arg)
    model = SomeModel(...)
    return ToolResult(
        content=[TextContent(type="text", text=render_some(model))],
        structured_content=model.model_dump(mode="json"),
    )
```

## Error result
```python
def _error_result(message: str) -> ToolResult:
    return ToolResult(content=[TextContent(type="text", text=message)])
```

## Model base (`_SafeModel`)
```python
class _SafeModel(BaseModel):
    def model_dump(self, *args, **kwargs):
        return _strip_non_finite(super().model_dump(*args, **kwargs))
```

## External numeric guard (`_finite`)
```python
import math

def _finite(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None
```

## Required-fields guard (`_require`)
```python
def _require(*fields):
    for name, val in fields:
        if val is None:
            return name
    return None

# Usage:
bad = _require(("price", price), ("close", prev_close))
if bad:
    return _error_result(f"**Missing {bad}.** Retry later.")
```

## Path resolution (must run BEFORE local imports)
```python
from pathlib import Path
import sys

_SCRIPT = Path(__file__).resolve()
_PROJECT_ROOT = _SCRIPT.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# Now safe to import project-local modules
from logging_setup import get_logger
from model.<name>_models import ...
```

## CWD-independent DB path
```python
_raw_db = os.getenv("MYAPP_DB_PATH", "data/app.db")
_db_p = Path(_raw_db)
DB_PATH = _db_p if _db_p.is_absolute() else (_PROJECT_ROOT / _db_p).resolve()
```

## Structured env var format (`.env`)
```dotenv
# ONE LINE. Single outer quotes. Valid JSON inside. No trailing comma.
CONFIG_JSON='{"a":"b","c":"d"}'
```

Parsed as:
```python
import json
_raw = os.getenv("CONFIG_JSON")
CONFIG = json.loads(_raw) if _raw else {}
```

## Logging (`logging_setup.py`) — copy verbatim from reference
- Console handler → `sys.stderr` (**never** stdout)
- Rotating file handler → `logs/<name>.log`
- Idempotent `setup_logging()`
- `get_logger(name)` returns a named logger that propagates to root

## `mcp.json` (portable — for Inspector, activated dev shell)
```json
{
  "mcpServers": {
    "<name>": {
      "command": "python",
      "args": ["mcp_servers\\<name>_mcp.py"],
      "cwd": "<absolute repo root>"
    }
  }
}
```

## `ollama_mcp.json` (absolute — for mcphost, launchers)
```json
{
  "mcpServers": {
    "<name>": {
      "command": "<absolute path to .venv python.exe>",
      "args": ["<absolute path to mcp_servers\\<name>_mcp.py>"],
      "cwd": "<absolute repo root>"
    }
  }
}
```

## Client transport (in `mcp_client.py` or equivalent)
```python
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
import sys

async def connect(server_path: str):
    transport = StdioTransport(
        command=sys.executable,          # NOT "python"
        args=[str(server_path)],
    )
    client = Client(transport)
    await client.__aenter__()
    return client
```

## Resource (markdown string)
```python
@mcp.resource("schema://<db>")
async def db_schema() -> str:
    return "# Schema\n\n| table | columns |\n|---|---|\n..."
```

## Prompt (pure string builder)
```python
@mcp.prompt()
def analyze_<thing>(arg: str) -> str:
    return f"""Analyze `{arg}` using the `<name>` MCP server.

1. Call `some_tool` with arg=`{arg}`.
2. Call `another_tool` for context.
3. Present results as a Markdown table with columns: …

Never fabricate values. If a tool returns an error, report it verbatim.
"""
```

## Test fixture — `_tool_funcs` (FastMCP 2.x)
```python
def _tool_funcs(server_module):
    """FastMCP's @mcp.tool() returns the raw function; grab it from the module."""
    tool_names = ["tool_a", "tool_b", ...]
    return {
        name: getattr(server_module, name)
        for name in tool_names
        if hasattr(server_module, name)
    }
```

## Test fixture — temp SQLite (if DB-backed)
```python
@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test.db"
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA_SQL)
    conn.executescript(SEED_SQL)
    conn.commit()
    conn.close()
    yield str(path)
```

## Test fixture — fake external API
```python
@pytest.fixture
def fake_api(server_module, monkeypatch):
    class FakeClient:
        def __init__(self, *a, **kw): pass
        def fetch(self, *a, **kw):
            return {"field": "value", ...}
    monkeypatch.setattr(server_module, "ApiClient", FakeClient)
    return FakeClient
```

---

# Best-practice rationale (why each pattern)

| Pattern | Why |
|---|---|
| `ToolResult` with both fields | LLM clients read `content` (markdown), programmatic clients read `structured_content` (JSON). Neither audience is forced to parse the other's format. |
| `_SafeModel.model_dump` | A single NaN/Inf/bytes value from any source (SQLite, API, JSON) crashes JSON serialisation on the wire. The base class guarantees it can never happen. |
| `_finite()` | yfinance / REST APIs / SQL aggregates return NaN for missing data. Coerce to `None` before it reaches a required field. |
| `_require()` | When a **required** field is missing, produce a readable error ("market closed, retry later") instead of a crash. |
| `sys.path.insert` before local imports | `python mcp_servers/foo.py` from another CWD fails on `from logging_setup import ...` without this. Must run **before** any project-local import. |
| Stderr logging | Stdout is the JSON-RPC wire. A single log line on stdout causes `Invalid JSON: trailing characters` on the client. |
| CWD-independent DB path | SQLite resolves relative paths against **process** CWD, not script location. A path relative to project root breaks the moment the client starts elsewhere. |
| `sys.executable` in transport | Guarantees child uses the same venv interpreter as the client. Bare `"python"` resolves to system Python when the shell isn't activated → import errors. |
| One-line JSON env var | `.env` is line-based, not Python. Multi-line structured values fail silently. Single-quoted JSON on one line is the only reliable form. |
| `cwd` in JSON | Even with absolute paths, some clients need `cwd` for relative reads (config files, DB paths) the server might do. Cheap insurance. |
| Offline tests | CI must not depend on network availability. Mock everything external; use temp files for DBs. |
| `ollama_mcp.json` variant | `mcphost` and desktop launchers don't always inherit an activated shell — absolute paths survive any launch method. |

---

# What "done" looks like

A new MCP server is **done** when:

- [ ] Server file at `mcp_servers/<name>_mcp.py` with all designed tools
- [ ] Models + renderers in `model/<name>_models.py`
- [ ] `python .\mcp_servers\<name>_mcp.py` starts with no traceback, waits silently
- [ ] `npx @modelcontextprotocol/inspector --catalog mcp_servers/mcp.json` connects, all tools listed, one tool call succeeds with **both** markdown and structured output
- [ ] `mcphost -m ollama:<tool-capable-model> --config mcp_servers/ollama_mcp.json` shows `Loaded N tools`
- [ ] `pytest -q` shows all tests passing with no warnings
- [ ] `README.md` and `SETUP.md` include copy-paste Inspector samples for every primitive
- [ ] `.env` includes any needed env vars in the correct format (see Config pattern)
- [ ] `pytest -m "not integration"` runs in under 5 seconds

If any box is unticked, the server is not done — say so explicitly rather than declaring victory.

---

# How to use this prompt

1. **Copy this entire prompt** into a chat.
2. **Answer Phase 0** questions (grouped A–J) as fully as you can.
3. **Review Phase 1 plan** the assistant produces.
4. Say **"approved — start implementation"** (or request changes).
5. Follow **Phase 3** verification checklist after each file.

If the assistant starts coding before Phase 0 is complete, tell it: *"Stop — you skipped Phase 0. Ask me the questions first."*