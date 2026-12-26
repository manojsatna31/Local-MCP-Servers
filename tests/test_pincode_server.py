"""Offline tests for mcp_servers/india_pincode_directory_mcp.py — tool tests.

Covers the single tool `search_pincode_directory` across the main scenarios:
exact match, district/state search, ranking, case-insensitivity, limits,
empty results, and the dual ToolResult output (markdown + JSON).
"""

import pytest


def test_search_by_exact_pincode(pincode_tools):
    result = pincode_tools["search_pincode_directory"](query="504273")
    sc = result.structured_content
    assert sc["query"] == "504273"
    assert sc["count"] == 1
    assert sc["records"][0]["pincode"] == "504273"
    assert sc["records"][0]["officename"] == "Kothimir B.O"


def test_search_by_district(pincode_tools):
    result = pincode_tools["search_pincode_directory"](query="ADILABAD")
    sc = result.structured_content
    assert sc["count"] == 3
    for r in sc["records"]:
        assert r["district"] == "ADILABAD"


def test_search_by_state(pincode_tools):
    result = pincode_tools["search_pincode_directory"](
        query="TELANGANA", limit=25
    )
    sc = result.structured_content
    assert sc["count"] == 3
    for r in sc["records"]:
        assert r["statename"] == "TELANGANA"


def test_search_ranking_district_before_division(pincode_tools):
    """Exact-district matches should outrank substring/division matches.

    Query `Thane` matches two records — both in THANE district (rank 0).
    If a future data set has a post office whose *division* is Thane but
    the *district* is not, that record should appear *after* the exact
    district matches.
    """
    result = pincode_tools["search_pincode_directory"](query="Thane")
    sc = result.structured_content
    assert sc["count"] >= 2
    assert sc["records"][0]["district"] == "THANE"


def test_search_case_insensitive(pincode_tools):
    """ILIKE handles mixed-case queries."""
    upper = pincode_tools["search_pincode_directory"](query="THANE")
    lower = pincode_tools["search_pincode_directory"](query="thane")
    assert upper.structured_content["count"] == lower.structured_content["count"]
    assert upper.structured_content["count"] == 2


def test_search_no_results(pincode_tools):
    result = pincode_tools["search_pincode_directory"](
        query="zzzzz_no_match_zzzzz"
    )
    sc = result.structured_content
    assert sc["count"] == 0
    assert sc["records"] == []


def test_search_no_results_markdown_message(pincode_tools):
    """The markdown content should say 'No matching …' on empty result."""
    result = pincode_tools["search_pincode_directory"](
        query="zzzzz_no_match"
    )
    assert "No matching" in result.content[0].text


def test_search_limit_capped_at_25(pincode_tools):
    """Limit > 25 is clamped to 25."""
    result = pincode_tools["search_pincode_directory"](
        query="TELANGANA", limit=100
    )
    sc = result.structured_content
    assert sc["count"] <= 25


def test_search_limit_floored_at_1(pincode_tools):
    """Limit < 1 is clamped to 1."""
    result = pincode_tools["search_pincode_directory"](
        query="Thane", limit=-5
    )
    sc = result.structured_content
    assert sc["count"] <= 1


def test_search_returns_markdown_and_structured(pincode_tools):
    """ToolResult must have both content (markdown) and structured_content."""
    result = pincode_tools["search_pincode_directory"](query="504273")
    assert result.content and result.content[0].text
    assert "Kothimir" in result.content[0].text
    assert result.structured_content is not None
    assert result.structured_content["count"] >= 1


def test_search_empty_query_returns_all_records(pincode_tools):
    """Empty query → LIKE '%%' matches everything, up to limit."""
    result = pincode_tools["search_pincode_directory"](query="", limit=10)
    sc = result.structured_content
    assert sc["count"] == 5