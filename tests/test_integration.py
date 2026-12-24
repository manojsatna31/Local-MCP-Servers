"""Integration tests that spawn the real MCP servers as subprocesses.

These are slower (~2–4 s) — skip them with `pytest -m "not integration"`.
No network calls: the stock server's yfinance is *not* mocked here, so
these tests are safe to run only when you're ok with the stock server
hitting Yahoo (in the happy-path count check we don't call any stock
tool — we only list tools/resources/prompts).
"""

import pytest

pytestmark = pytest.mark.integration


async def test_registry_counts():
    """Boot both servers, verify tool/resource/prompt counts."""
    from mcp_manager import close_servers, create_tool_registry

    clients, tools, resources, prompts = await create_tool_registry(
        [
            "mcp_servers/indian_stock_market_mcp.py",
            "mcp_servers/college_mcp.py",
        ]
    )
    try:
        assert len(tools) == 16, f"expected 16 tools, got {len(tools)}"
        assert len(resources) == 11, f"expected 11 resources, got {len(resources)}"
        assert len(prompts) == 8, f"expected 8 prompts, got {len(prompts)}"
    finally:
        await close_servers(clients)