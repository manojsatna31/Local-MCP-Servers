"""Tests for MCP prompt functions — verify argument interpolation.

Prompts are pure string builders: no DB, no network. Each prompt is a
function that returns a Markdown instruction string with arguments
interpolated via f-strings. These tests confirm:

1. Every prompt is callable (the @mcp.prompt decorator returned the raw fn).
2. Required arguments appear in the expanded text.
3. Defaults are applied when args are omitted.
4. Custom arguments override defaults.
"""

import inspect


STOCK_PROMPTS = [
    "analyze_stock",
    "market_snapshot",
    "research_company",
    "review_dividends",
]

COLLEGE_PROMPTS = [
    "find_colleges",
    "analyze_student",
    "audit_fee_defaulters",
    "compare_colleges",
]


# ════════════════════════════════════════════════════════════════
# Decorator sanity
# ════════════════════════════════════════════════════════════════


def test_stock_prompts_are_callable():
    from mcp_servers import indian_stock_market_mcp as stock
    for name in STOCK_PROMPTS:
        assert callable(getattr(stock, name)), f"stock.{name} not callable"


def test_college_prompts_are_callable():
    from mcp_servers import college_mcp
    for name in COLLEGE_PROMPTS:
        assert callable(getattr(college_mcp, name)), f"college.{name} not callable"


def test_prompts_are_sync_functions():
    """Prompts are pure string builders — they must not be coroutines."""
    from mcp_servers import indian_stock_market_mcp as stock
    from mcp_servers import college_mcp
    for name in STOCK_PROMPTS:
        assert not inspect.iscoroutinefunction(getattr(stock, name))
    for name in COLLEGE_PROMPTS:
        assert not inspect.iscoroutinefunction(getattr(college_mcp, name))


# ════════════════════════════════════════════════════════════════
# Stock server prompts
# ════════════════════════════════════════════════════════════════


def test_analyze_stock_prompt_default_exchange():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.analyze_stock("TCS")
    assert "TCS" in text
    assert "NSE" in text  # default exchange
    # Tool invocations called out in the prompt
    for tool in ["get_stock_quote", "get_company_info", "get_key_stats",
                 "get_stock_history", "get_stock_news", "get_corporate_actions"]:
        assert tool in text, f"tool {tool} not mentioned in analyze_stock"


def test_analyze_stock_prompt_custom_exchange():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.analyze_stock("RELIANCE", "BSE")
    assert "RELIANCE" in text
    assert "BSE" in text


def test_market_snapshot_prompt_default_indices():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.market_snapshot()
    # Default is "NIFTY50,BANKNIFTY,INDIAVIX"
    assert "NIFTY50" in text
    assert "BANKNIFTY" in text
    assert "INDIAVIX" in text


def test_market_snapshot_prompt_custom_indices():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.market_snapshot("NIFTYIT,NIFTYPHARMA")
    assert "NIFTYIT" in text
    assert "NIFTYPHARMA" in text
    # Custom override must not include the defaults
    assert "NIFTY50" not in text
    assert "BANKNIFTY" not in text


def test_research_company_prompt():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.research_company("INFY")
    assert "INFY" in text
    assert "Research Brief" in text
    for tool in ["get_company_info", "get_key_stats", "get_stock_history",
                 "get_corporate_actions", "get_stock_news"]:
        assert tool in text


def test_review_dividends_prompt():
    from mcp_servers import indian_stock_market_mcp as stock
    text = stock.review_dividends("ITC")
    assert "ITC" in text
    assert "get_corporate_actions" in text
    assert "Dividend" in text


# ════════════════════════════════════════════════════════════════
# College server prompts
# ════════════════════════════════════════════════════════════════


def test_find_colleges_prompt_with_city():
    from mcp_servers import college_mcp
    text = college_mcp.find_colleges(city="Mumbai")
    assert "Mumbai" in text
    assert "list_colleges" in text
    assert "college_summary" in text


def test_find_colleges_prompt_with_type():
    from mcp_servers import college_mcp
    text = college_mcp.find_colleges(city="Pune", college_type="Engineering")
    assert "Pune" in text
    assert "Engineering" in text


def test_find_colleges_prompt_no_filters():
    from mcp_servers import college_mcp
    text = college_mcp.find_colleges()
    # The "no filters" branch adds the "any type anywhere" qualifier
    assert "any type anywhere" in text


def test_analyze_student_prompt():
    from mcp_servers import college_mcp
    text = college_mcp.analyze_student("STU20230042")
    assert "STU20230042" in text
    assert "student_profile" in text
    assert "search_students" in text
    assert "read_query" in text


def test_audit_fee_defaulters_prompt_custom():
    from mcp_servers import college_mcp
    text = college_mcp.audit_fee_defaulters(min_outstanding=50000, limit=10)
    # Argument appears both in the tool call and in a formatted header
    assert "50000" in text or "50,000" in text
    assert "10" in text
    assert "fee_defaulters" in text
    assert "college_summary" in text


def test_audit_fee_defaulters_prompt_defaults():
    from mcp_servers import college_mcp
    text = college_mcp.audit_fee_defaulters()
    assert "20000" in text or "20,000" in text  # default min_outstanding
    assert "20" in text  # default limit


def test_compare_colleges_prompt():
    from mcp_servers import college_mcp
    text = college_mcp.compare_colleges("C001", "C002")
    assert "C001" in text
    assert "C002" in text
    assert "college_summary" in text
    assert "Verdict" in text


# ════════════════════════════════════════════════════════════════
# Cross-cutting: every prompt is non-empty markdown
# ════════════════════════════════════════════════════════════════


def test_all_stock_prompts_return_markdown():
    from mcp_servers import indian_stock_market_mcp as stock
    texts = [
        stock.analyze_stock("TCS"),
        stock.market_snapshot(),
        stock.research_company("INFY"),
        stock.review_dividends("ITC"),
    ]
    for text in texts:
        assert isinstance(text, str)
        assert len(text) > 100  # each prompt is a multi-step instruction
        assert "###" in text  # markdown headings


def test_all_college_prompts_return_markdown():
    from mcp_servers import college_mcp
    texts = [
        college_mcp.find_colleges(city="Mumbai"),
        college_mcp.analyze_student("STU001"),
        college_mcp.audit_fee_defaulters(),
        college_mcp.compare_colleges("C001", "C002"),
    ]
    for text in texts:
        assert isinstance(text, str)
        assert len(text) > 100
        # Well-structured: at least one of a heading, a table, or a numbered list
        assert ("###" in text) or ("|" in text) or ("1." in text)