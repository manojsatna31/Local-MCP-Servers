"""Tests for MCP resource functions — verify each returns expected content.

Resources are exposed as markdown strings via @mcp.resource(). The decorator
returns the original function, so we call it directly from the module
namespace — no MCP protocol, no subprocess, fast.
"""

import inspect

import pytest


# ════════════════════════════════════════════════════════════════
# Decorator sanity — the resource functions are callable and stay async
# ════════════════════════════════════════════════════════════════

STOCK_RESOURCES = [
    "supported",
    "index_aliases",
    "exchanges_reference",
    "stocks_reference",
    "stock_tool_catalog",
    "sample_symbols",
]

COLLEGE_RESOURCES = [
    "sources_overview",
    "college_db_schema",
    "table_schema",
    "college_db_stats",
    "tool_catalog",
    "all_colleges",
]

COLLEGE_ASYNC_RESOURCES = [
    "college_db_schema",
    "table_schema",
    "college_db_stats",
    "all_colleges",
]


def test_stock_resources_are_callable():
    from mcp_servers import indian_stock_market_mcp as stock
    for name in STOCK_RESOURCES:
        assert callable(getattr(stock, name)), f"stock.{name} not callable"


def test_college_resources_are_callable():
    from mcp_servers import college_mcp
    for name in COLLEGE_RESOURCES:
        assert callable(getattr(college_mcp, name)), f"college.{name} not callable"


def test_async_college_resources_stay_coroutines():
    """The @mcp.resource decorator must not wrap async resources in sync."""
    from mcp_servers import college_mcp
    for name in COLLEGE_ASYNC_RESOURCES:
        fn = getattr(college_mcp, name)
        assert inspect.iscoroutinefunction(fn), f"{name} not a coroutine function"


def test_sync_stock_resources_are_sync():
    """The stock resources are plain sync functions (no DB access)."""
    from mcp_servers import indian_stock_market_mcp as stock
    for name in STOCK_RESOURCES:
        fn = getattr(stock, name)
        assert not inspect.iscoroutinefunction(fn), f"stock.{name} should be sync"


# ════════════════════════════════════════════════════════════════
# Stock server resources — static markdown, no DB
# ════════════════════════════════════════════════════════════════


def test_supported_resource():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.supported()
    assert "Indian Stock Market MCP" in text
    assert "NSE" in text and "BSE" in text
    assert "get_stock_quote" in text
    assert "Periods" in text
    assert "Intervals" in text


def test_index_aliases_resource():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.index_aliases()
    assert "| alias | ticker |" in text
    assert "NIFTY50" in text
    assert "^NSEI" in text  # NIFTY50 → ^NSEI mapping


def test_index_aliases_uses_live_tickers():
    """The resource is driven by the module-level INDEX_TICKERS, so it must
    contain at least the fallback keys if .env is missing."""
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.index_aliases()
    # Every key in INDEX_TICKERS should appear in the rendered table
    for alias in stock.INDEX_TICKERS:
        assert alias in text, f"alias {alias} missing from index_aliases resource"


def test_exchanges_reference_resource():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.exchanges_reference()
    assert "NSE" in text and "BSE" in text
    assert ".NS" in text and ".BO" in text


def test_stocks_reference_resource():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.stocks_reference()
    # Periods
    for period in ["5d", "1mo", "1y", "max"]:
        assert period in text
    # Intervals
    for interval in ["1d", "1wk"]:
        assert interval in text
    # Tool names referenced
    assert "get_stock_quote" in text
    assert "get_index" in text


def test_stock_tool_catalog_resource():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.stock_tool_catalog()
    for tool in [
        "get_stock_quote",
        "get_stock_history",
        "get_stock_news",
        "get_company_info",
        "get_index",
        "get_key_stats",
        "get_corporate_actions",
    ]:
        assert tool in text, f"tool {tool} missing from stock catalog"


def test_sample_symbols_resource():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.sample_symbols()
    for sym in ["TCS", "RELIANCE", "INFY", "HDFCBANK", "ITC"]:
        assert sym in text


# ════════════════════════════════════════════════════════════════
# College server resources — static + DB-backed
# ════════════════════════════════════════════════════════════════


def test_sources_overview_resource():
    from mcp_servers import college_mcp
    text = college_mcp.sources_overview()
    assert "CONFIGURED DATA SOURCES" in text
    assert "college_main" in text
    assert "sqlite" in text
    assert "read_only=True" in text


async def test_college_db_schema_resource(college_server):
    text = await college_server.college_db_schema()
    assert "College DB schema" in text
    # Every seeded table should appear as a ## heading
    for tbl in [
        "colleges", "students", "student_fees",
        "university_results", "college_exams",
        "faculty", "staff", "departments",
    ]:
        assert f"## {tbl}" in text, f"table {tbl} missing from schema resource"
    # Column names shown
    assert "college_id" in text
    assert "student_id" in text


async def test_table_schema_resource_valid_table(college_server):
    text = await college_server.table_schema("students")
    assert "Table: students" in text
    assert "student_id" in text
    assert "student_name" in text
    assert "college_id" in text


async def test_table_schema_resource_unknown_table(college_server):
    text = await college_server.table_schema("nope_no_such_table")
    assert "not found" in text.lower()
    assert "nope_no_such_table" in text


async def test_college_db_stats_resource(college_server):
    text = await college_server.college_db_stats()
    assert "College DB row counts" in text
    assert "colleges" in text
    assert "students" in text
    assert "rows" in text  # format: "N rows"


def test_college_tool_catalog_resource():
    from mcp_servers import college_mcp
    text = college_mcp.tool_catalog()
    for tool in [
        "list_colleges",
        "student_profile",
        "search_students",
        "fee_defaulters",
        "college_summary",
        "list_tables",
        "describe_table",
        "read_query",
        "list_sources",
    ]:
        assert tool in text, f"tool {tool} missing from college catalog"


async def test_all_colleges_resource(college_server):
    text = await college_server.all_colleges()
    assert "Test Engineering College" in text
    assert "Test Arts College" in text
    assert "C001" in text
    assert "C002" in text


# ════════════════════════════════════════════════════════════════
# Cross-server: the shared `catalog://tools` URI has distinct content
# ════════════════════════════════════════════════════════════════


def test_catalog_tools_differs_between_servers():
    """Both servers expose catalog://tools but with distinct content."""
    from mcp_servers import indian_stock_market_mcp as stock
    from mcp_servers import college_mcp

    stock_text = stock.stock_tool_catalog()
    college_text = college_mcp.tool_catalog()

    assert stock_text != college_text
    assert "Indian Stock Market MCP" in stock_text
    assert "College Info MCP" in college_text


# ════════════════════════════════════════════════════════════════
# Smoke: every callable resource returns a non-empty string
# ════════════════════════════════════════════════════════════════


def test_all_stock_resources_return_nonempty_strings():
    from mcp_servers import indian_stock_market_mcp as stock
    for name in STOCK_RESOURCES:
        text = getattr(stock, name)()
        assert isinstance(text, str), f"{name} did not return str"
        assert len(text) > 20, f"{name} returned suspiciously short content"


async def test_all_college_resources_return_nonempty_strings(college_server):
    from mcp_servers import college_mcp
    # Sync resources
    for name in ["sources_overview", "tool_catalog"]:
        text = getattr(college_mcp, name)()
        assert isinstance(text, str) and len(text) > 20
    # Async resources (table_schema needs an arg — call with a valid table)
    for name in ["college_db_schema", "college_db_stats", "all_colleges"]:
        text = await getattr(college_mcp, name)()
        assert isinstance(text, str) and len(text) > 20
    text = await college_mcp.table_schema("colleges")
    assert isinstance(text, str) and len(text) > 20