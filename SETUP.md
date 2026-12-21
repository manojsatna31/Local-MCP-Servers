
## Step 2 — Create the Python environment

**Windows (PowerShell):**

Windows:

```bash
python -m venv .venv)
.venv\Scripts\activate
```


**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Verify** — your prompt now starts with `(.venv)`.

> Every time you open a new terminal to run this project, activate `.venv` again first.



## Step 3 — Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**Verify:**

```bash
python -c "import fastapi, streamlit, langchain_chroma, flashrank; print('Dependencies OK')"
```

> Do not run `pip freeze > requirements.txt` — it would overwrite the project's pinned dependencies with machine-specific packages.

## DB Setup
python load_and_query.py --load



## New LIb
pip install aiosqlite
pip install aiohttp
pip install polars


### Test MCP Server
npx @modelcontextprotocol/inspector python mcp_servers/college_mcp.py

npx @modelcontextprotocol/inspector --catalog mcp_servers/mcp.json


go install github.com/mark3labs/mcphost@latest

mcphost -m ollama:qwen3.8:latest --config "D:\Tech-Work\ollama_mcp.json"


export OPENROUTER_API_KEY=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
