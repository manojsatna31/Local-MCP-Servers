"""Tests for India Pincode MCP resources.

Resources on this server return **JSON strings** (unlike stock/college
which return markdown). Each test parses the JSON and asserts on the
structure. All tests are offline — they use the `pincode_server` fixture
which loads 5 deterministic records into an in-memory DuckDB connection.
"""

import inspect
import json

import pytest


PINCODE_RESOURCES = [
    "pincode_stats",
    "pincode_schema",
    "pincode_sample",
    "pincode_states",
    "pincode_by_state",
    "pincode_by_code",
]


# ════════════════════════════════════════════════════════════════
# Decorator sanity
# ════════════════════════════════════════════════════════════════


def test_pincode_resources_are_callable():
    from mcp_servers import india_pincode_directory_mcp as server
    for name in PINCODE_RESOURCES:
        assert callable(getattr(server, name)), f"{name} not callable"


def test_pincode_resources_are_sync():
    """All pincode resources are plain sync functions — DuckDB is instant."""
    from mcp_servers import india_pincode_directory_mcp as server
    for name in PINCODE_RESOURCES:
        fn = getattr(server, name)
        assert not inspect.iscoroutinefunction(fn), (
            f"{name} should be sync — DuckDB in-memory is sub-millisecond"
        )


# ════════════════════════════════════════════════════════════════
# pincode://stats
# ════════════════════════════════════════════════════════════════


def test_pincode_stats_counts(pincode_server):
    data = json.loads(pincode_server.pincode_stats())
    assert data["total_records"] == 5
    assert data["distinct_pincodes"] == 3   # 504273, 504001, 400601
    assert data["states"] == 2              # TELANGANA, MAHARASHTRA


def test_pincode_stats_columns(pincode_server):
    data = json.loads(pincode_server.pincode_stats())
    for col in (
            "circlename", "regionname", "divisionname", "officename",
            "pincode", "officetype", "delivery", "district",
            "statename", "latitude", "longitude",
    ):
        assert col in data["columns"], f"missing column {col}"


# ════════════════════════════════════════════════════════════════
# pincode://schema
# ════════════════════════════════════════════════════════════════


def test_pincode_schema_describes_columns(pincode_server):
    data = json.loads(pincode_server.pincode_schema())
    assert "columns" in data
    assert "search_hint" in data
    cols = data["columns"]
    for col in ("pincode", "officename", "district", "statename",
                "officetype", "delivery"):
        assert col in cols, f"schema missing description for {col}"
        assert isinstance(cols[col], str) and len(cols[col]) > 5


def test_pincode_schema_mentions_search_tool(pincode_server):
    data = json.loads(pincode_server.pincode_schema())
    assert "search_pincode_directory" in data["search_hint"]


# ════════════════════════════════════════════════════════════════
# pincode://sample
# ════════════════════════════════════════════════════════════════


def test_pincode_sample_returns_five_rows(pincode_server):
    data = json.loads(pincode_server.pincode_sample())
    assert isinstance(data, list)
    assert len(data) == 5


def test_pincode_sample_rows_have_expected_fields(pincode_server):
    data = json.loads(pincode_server.pincode_sample())
    for row in data:
        assert "pincode" in row
        assert "officename" in row
        assert "district" in row
        assert "statename" in row


# ════════════════════════════════════════════════════════════════
# pincode://states
# ════════════════════════════════════════════════════════════════


def test_pincode_states_lists_both_states(pincode_server):
    data = json.loads(pincode_server.pincode_states())
    assert isinstance(data, list)
    assert len(data) == 2
    names = {row["state"] for row in data}
    assert names == {"TELANGANA", "MAHARASHTRA"}


def test_pincode_states_sorted_by_count_desc(pincode_server):
    """TELANGANA has 3 records, MAHARASHTRA has 2 → TELANGANA first."""
    data = json.loads(pincode_server.pincode_states())
    assert data[0]["state"] == "TELANGANA"
    assert data[0]["records"] == 3
    assert data[1]["state"] == "MAHARASHTRA"
    assert data[1]["records"] == 2
    # Strictly descending
    counts = [row["records"] for row in data]
    assert counts == sorted(counts, reverse=True)


# ════════════════════════════════════════════════════════════════
# pincode://state/{statename}
# ════════════════════════════════════════════════════════════════


def test_pincode_by_state_valid(pincode_server):
    data = json.loads(pincode_server.pincode_by_state("TELANGANA"))
    assert data["state"] == "TELANGANA"
    assert data["total_records"] == 3
    assert len(data["districts"]) == 1
    assert data["districts"][0]["district"] == "ADILABAD"
    assert data["districts"][0]["records"] == 3
    # 504001 appears twice, 504273 once → 2 distinct
    assert data["districts"][0]["pincodes"] == 2


def test_pincode_by_state_case_insensitive(pincode_server):
    """The query uses UPPER() on both sides — lowercase input works."""
    data = json.loads(pincode_server.pincode_by_state("telangana"))
    assert data["state"] == "telangana"   # echoed back as submitted
    assert data["total_records"] == 3


def test_pincode_by_state_unknown_returns_error(pincode_server):
    data = json.loads(pincode_server.pincode_by_state("NO_SUCH_STATE"))
    assert "error" in data
    assert "NO_SUCH_STATE" in data["error"]


# ════════════════════════════════════════════════════════════════
# pincode://pincode/{code}
# ════════════════════════════════════════════════════════════════


def test_pincode_by_code_valid(pincode_server):
    data = json.loads(pincode_server.pincode_by_code("504001"))
    assert data["pincode"] == "504001"
    assert data["count"] == 2
    names = {r["officename"] for r in data["records"]}
    assert names == {"Adilabad H.O", "Adilabad B.O"}


def test_pincode_by_code_whitespace_trimmed(pincode_server):
    """The handler does code.strip() before querying."""
    data = json.loads(pincode_server.pincode_by_code("  504273  "))
    assert data["count"] == 1
    assert data["records"][0]["pincode"] == "504273"


def test_pincode_by_code_unknown_returns_error(pincode_server):
    data = json.loads(pincode_server.pincode_by_code("999999"))
    assert "error" in data
    assert "999999" in data["error"]


# ════════════════════════════════════════════════════════════════
# Cross-cutting: every resource returns valid JSON
# ════════════════════════════════════════════════════════════════


def test_all_pincode_resources_return_valid_json(pincode_server):
    texts = [
        pincode_server.pincode_stats(),
        pincode_server.pincode_schema(),
        pincode_server.pincode_sample(),
        pincode_server.pincode_states(),
        pincode_server.pincode_by_state("TELANGANA"),
        pincode_server.pincode_by_code("504001"),
    ]
    for text in texts:
        assert isinstance(text, str)
        assert len(text) > 20
        data = json.loads(text)      # must parse
        assert data                  # must be non-empty (dict or list)