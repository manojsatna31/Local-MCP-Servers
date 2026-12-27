"""Offline tests for mcp_servers/india_pincode_directory_mcp.py.

Covers the search tool, both renderers, all resources and prompts, and
the import-time / main-block code paths.

The `pincode_tools` fixture lives in conftest.py and depends on pytest's
`tmp_path`. On this machine pytest's base temp folder
(%TEMP%\\pytest-of-<user>) is stale and raises PermissionError [WinError 5]
at fixture setup, erroring every test before the server is imported.
The local `tmp_path` override below replaces the builtin fixture for this
module, so conftest's `pincode_tools` receives a working temp directory.
"""

import json
import runpy
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tmp_path():
    """Replacement for pytest's tmp_path that avoids its base temp folder."""
    try:
        path = Path(tempfile.mkdtemp(prefix="pincode_test_"))
    except OSError:  # system temp unusable, fall back inside the project
        fallback = Path.cwd() / ".pytest_tmp"
        fallback.mkdir(parents=True, exist_ok=True)
        path = Path(tempfile.mkdtemp(prefix="pincode_test_", dir=fallback))
    yield path
    shutil.rmtree(path, ignore_errors=True)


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
    result = pincode_tools["search_pincode_directory"](query="TELANGANA", limit=25)
    sc = result.structured_content
    assert sc["count"] == 3
    for r in sc["records"]:
        assert r["statename"] == "TELANGANA"


def test_search_ranking_district_before_division(pincode_tools):
    """Exact-district matches should outrank substring/division matches.

    Query `Thane` matches two records, both in THANE district (rank 0).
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
    result = pincode_tools["search_pincode_directory"](query="zzzzz_no_match_zzzzz")
    sc = result.structured_content
    assert sc["count"] == 0
    assert sc["records"] == []


def test_search_no_results_markdown_message(pincode_tools):
    """The markdown content should say 'No matching ...' on empty result."""
    result = pincode_tools["search_pincode_directory"](query="zzzzz_no_match")
    assert "No matching" in result.content[0].text


def test_search_limit_capped_at_25(pincode_tools):
    """Limit > 25 is clamped to 25."""
    result = pincode_tools["search_pincode_directory"](query="TELANGANA", limit=100)
    sc = result.structured_content
    assert sc["count"] <= 25


def test_search_limit_floored_at_1(pincode_tools):
    """Limit < 1 is clamped to 1."""
    result = pincode_tools["search_pincode_directory"](query="Thane", limit=-5)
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
    """Empty query -> LIKE '%%' matches everything, up to limit."""
    result = pincode_tools["search_pincode_directory"](query="", limit=10)
    sc = result.structured_content
    assert sc["count"] == 5


# ════════════════════════════════════════════════════════════════
# Helpers for the tests below
# ════════════════════════════════════════════════════════════════

_COLUMNS = [
    "circlename",
    "regionname",
    "divisionname",
    "officename",
    "pincode",
    "officetype",
    "delivery",
    "district",
    "statename",
    "latitude",
    "longitude",
]


def _fn(server, name):
    """Raw function behind a FastMCP tool/resource/prompt decorator."""
    obj = getattr(server, name)
    return getattr(obj, "fn", obj)


def _rec(
    pincode,
    officename,
    district="ADILABAD",
    statename="TELANGANA",
    officetype="BO",
    delivery="Delivery",
):
    return SimpleNamespace(
        pincode=pincode,
        officename=officename,
        district=district,
        statename=statename,
        officetype=officetype,
        delivery=delivery,
    )


def _row(
    pincode,
    officename,
    district="TESTDIST",
    statename="TESTSTATE",
    divisionname="Test Division",
):
    return (
        "Test Circle",
        "Test Region",
        divisionname,
        officename,
        pincode,
        "BO",
        "Delivery",
        district,
        statename,
        "19.0",
        "78.0",
    )


def _set_con(server, monkeypatch, rows):
    """Replace server.con with a DuckDB table holding only ``rows``."""
    import duckdb

    con = duckdb.connect(":memory:")
    cols = ", ".join(f"{c} VARCHAR" for c in _COLUMNS)
    con.execute(f"CREATE TABLE directory ({cols})")
    placeholders = ", ".join("?" * len(_COLUMNS))
    con.executemany(f"INSERT INTO directory VALUES ({placeholders})", rows)
    monkeypatch.setattr(server, "con", con)
    return con


# ════════════════════════════════════════════════════════════════
# Renderers (render_pincode_summary is not used by the tool, so the
# original tool-only tests never covered it)
# ════════════════════════════════════════════════════════════════


class TestRenderSummary:
    def test_empty(self, pincode_server):
        assert pincode_server.render_pincode_summary([]) == (
            "No matching post offices found."
        )

    def test_single_pincode(self, pincode_server):
        text = pincode_server.render_pincode_summary(
            [
                _rec("504001", "Adilabad H.O", officetype="HO"),
                _rec("504001", "Adilabad B.O"),
            ]
        )
        assert (
            "Found 2 post office(s) across 1 pincode(s) in ADILABAD, TELANGANA:" in text
        )
        assert "Primary: 504001" in text
        assert "Adilabad H.O, Adilabad B.O" in text
        assert "Other pincodes" not in text

    def test_multiple_pincodes_with_overflow(self, pincode_server):
        records = [_rec("400001", f"Primary {i} B.O") for i in range(6)]
        records += [_rec("400002", f"Other {i} B.O") for i in range(5)]
        records += [_rec("400003", "Solo B.O")]
        text = pincode_server.render_pincode_summary(records)
        assert "Found 12 post office(s) across 3 pincode(s)" in text
        assert "Primary: 400001" in text
        assert "+2 more" in text  # 6 primary offices, 4 shown
        assert "Other pincodes in the same district:" in text
        assert "400002" in text and "400003" in text
        assert "Solo B.O" in text


class TestRenderTable:
    def test_empty(self, pincode_server):
        assert pincode_server.render_pincode_table([]) == (
            "No matching post offices found."
        )

    def test_grouping_primary_marker_and_overflow(self, pincode_server):
        records = [
            _rec("400601", "Thane H.O", "THANE", "MAHARASHTRA", "HO", "Delivery"),
            _rec("400601", "Thane B.O", "THANE", "MAHARASHTRA", "BO", "Non-Delivery"),
            _rec("400601", "Thane East B.O", "THANE", "MAHARASHTRA"),
            _rec("400601", "Thane West B.O", "THANE", "MAHARASHTRA"),
            _rec("504001", "Adilabad H.O", officetype="HO"),
        ]
        text = pincode_server.render_pincode_table(records)
        assert "| Pincode | Post Offices | Type | Delivery |" in text
        assert "400601 **(primary)**" in text
        assert "+1 more" in text  # 4 offices on 400601, 3 shown
        assert "BO, HO" in text
        assert "Delivery, Non-Delivery" in text
        assert "| 504001 | Adilabad H.O | HO | Delivery |" in text


# ════════════════════════════════════════════════════════════════
# Search: ranking paths and limits the seed data alone cannot prove
# ════════════════════════════════════════════════════════════════


class TestSearchRankingAndLimits:
    @pytest.mark.parametrize(
        "query,count",
        [
            ("Kothimir B.O", 1),  # exact office name
            ("ADILA", 3),  # district substring
            ("Kothi", 1),  # office name substring
            ("Adilabad Division", 3),  # division
            ("Hyderabad Region", 3),  # region
            ("Telangana Circle", 3),  # circle
            ("  Thane  ", 2),  # surrounding whitespace stripped
        ],
    )
    def test_match_paths(self, pincode_tools, query, count):
        result = pincode_tools["search_pincode_directory"](query=query)
        assert result.structured_content["count"] == count

    def test_sql_injection_text_matches_nothing(self, pincode_tools):
        result = pincode_tools["search_pincode_directory"](query="' OR 1=1 --")
        assert result.structured_content["count"] == 0

    def test_district_exact_outranks_division_only(
        self, pincode_server, pincode_tools, monkeypatch
    ):
        _set_con(
            pincode_server,
            monkeypatch,
            [
                _row(
                    "400001",
                    "Mumbai B.O",
                    district="MUMBAI",
                    statename="MAHARASHTRA",
                    divisionname="Thane Division",
                ),
                _row(
                    "400601",
                    "Thane H.O",
                    district="THANE",
                    statename="MAHARASHTRA",
                    divisionname="Thane Division",
                ),
            ],
        )
        result = pincode_tools["search_pincode_directory"](query="Thane")
        records = result.structured_content["records"]
        assert [r["district"] for r in records] == ["THANE", "MUMBAI"]

    def test_limit_really_capped_at_25(
        self, pincode_server, pincode_tools, monkeypatch
    ):
        _set_con(
            pincode_server,
            monkeypatch,
            [_row(f"7000{i:02d}", f"Office {i} B.O") for i in range(30)],
        )
        search = pincode_tools["search_pincode_directory"]
        assert search(query="TESTSTATE", limit=100).structured_content["count"] == 25
        assert search(query="TESTSTATE", limit=25).structured_content["count"] == 25
        assert search(query="TESTSTATE", limit=1).structured_content["count"] == 1


# ════════════════════════════════════════════════════════════════
# Resources
# ════════════════════════════════════════════════════════════════


class TestResources:
    def test_stats(self, pincode_server):
        data = json.loads(_fn(pincode_server, "pincode_stats")())
        assert data["total_records"] == 5
        assert data["distinct_pincodes"] == 3
        assert data["states"] == 2
        assert data["columns"] == _COLUMNS

    def test_stats_when_count_queries_return_no_row(self, pincode_server, monkeypatch):
        class Cursor:
            description = [("pincode",), ("district",)]

            def fetchone(self):
                return None

            def fetchall(self):
                return []

        class FakeCon:
            def execute(self, sql, params=None):
                return Cursor()

        monkeypatch.setattr(pincode_server, "con", FakeCon())
        data = json.loads(_fn(pincode_server, "pincode_stats")())
        assert data == {
            "total_records": 0,
            "distinct_pincodes": 0,
            "states": 0,
            "columns": ["pincode", "district"],
        }

    def test_schema(self, pincode_server):
        data = json.loads(_fn(pincode_server, "pincode_schema")())
        assert set(data["columns"]) == set(_COLUMNS)
        assert "search_pincode_directory" in data["search_hint"]

    def test_sample(self, pincode_server):
        rows = json.loads(_fn(pincode_server, "pincode_sample")())
        assert len(rows) == 5
        assert "Kothimir B.O" in {r["officename"] for r in rows}

    def test_states(self, pincode_server):
        rows = json.loads(_fn(pincode_server, "pincode_states")())
        assert rows == [
            {"state": "TELANGANA", "records": 3},
            {"state": "MAHARASHTRA", "records": 2},
        ]

    def test_by_state_known_case_insensitive(self, pincode_server):
        data = json.loads(_fn(pincode_server, "pincode_by_state")("telangana"))
        assert data["state"] == "telangana"
        assert data["total_records"] == 3
        assert data["districts"] == [
            {"district": "ADILABAD", "records": 3, "pincodes": 2}
        ]

    def test_by_state_unknown(self, pincode_server):
        data = json.loads(_fn(pincode_server, "pincode_by_state")("ATLANTIS"))
        assert data == {"error": "No records found for state 'ATLANTIS'."}

    def test_by_code_known_and_whitespace(self, pincode_server):
        by_code = _fn(pincode_server, "pincode_by_code")
        data = json.loads(by_code("504001"))
        assert data["pincode"] == "504001"
        assert data["count"] == 2
        assert {r["officename"] for r in data["records"]} == {
            "Adilabad H.O",
            "Adilabad B.O",
        }
        assert json.loads(by_code(" 504001 "))["count"] == 2

    def test_by_code_unknown(self, pincode_server):
        data = json.loads(_fn(pincode_server, "pincode_by_code")("999999"))
        assert data == {"error": "No records found for pincode '999999'."}


# ════════════════════════════════════════════════════════════════
# Prompts
# ════════════════════════════════════════════════════════════════


class TestPrompts:
    def test_lookup_pincode_prompt(self, pincode_server):
        text = _fn(pincode_server, "lookup_pincode_prompt")("504273")
        assert "Look up PIN code 504273" in text
        assert "pincode://pincode/504273" in text

    def test_find_post_offices_prompt_with_and_without_state(self, pincode_server):
        prompt = _fn(pincode_server, "find_post_offices_prompt")
        assert "Find post offices in THANE using" in prompt("THANE")
        assert "in THANE in state MAHARASHTRA" in prompt("THANE", "MAHARASHTRA")

    def test_state_overview_prompt(self, pincode_server):
        text = _fn(pincode_server, "state_overview_prompt")("TELANGANA")
        assert "Summarise the postal network for TELANGANA" in text
        assert "pincode://state/TELANGANA" in text

    def test_pincode_validation_prompt(self, pincode_server):
        text = _fn(pincode_server, "pincode_validation_prompt")("504273, 400601")
        assert "504273, 400601" in text
        assert "code | status | state | district | #offices" in text

    def test_nearby_analysis_prompt_default_and_custom_radius(self, pincode_server):
        prompt = _fn(pincode_server, "nearby_analysis_prompt")
        assert "approximate radius: 50 km" in prompt("504273")
        assert "approximate radius: 10 km" in prompt("504273", "10 km")


# ════════════════════════════════════════════════════════════════
# Entry point + import-time branches (kept last: they re-execute the
# server module with runpy)
# ════════════════════════════════════════════════════════════════


class TestEntryPoint:
    def test_main_block_runs_server(self, pincode_server, monkeypatch):
        calls = []
        monkeypatch.setattr(
            type(pincode_server.mcp), "run", lambda self: calls.append(True)
        )
        runpy.run_path(pincode_server.__file__, run_name="__main__")
        assert calls == [True]

    def test_project_root_inserted_into_sys_path_only_once(
        self, pincode_server, monkeypatch
    ):
        root = str(pincode_server._PROJECT_ROOT)
        # Remove EVERY occurrence, sys.path.remove() deletes only the first
        # and the root can be present twice (pytest rootdir + conftest).
        monkeypatch.setattr(sys, "path", [p for p in sys.path if p != root])
        runpy.run_path(pincode_server.__file__, run_name="pincode_import_test")
        assert sys.path.count(root) == 1
        runpy.run_path(pincode_server.__file__, run_name="pincode_import_test")
        assert sys.path.count(root) == 1

    def test_missing_csv_raises_at_import(self, pincode_server, monkeypatch):
        monkeypatch.setattr(Path, "exists", lambda self: False)
        with pytest.raises(FileNotFoundError, match="Pincode CSV not found"):
            runpy.run_path(pincode_server.__file__, run_name="pincode_import_test")
