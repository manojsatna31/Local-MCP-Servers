"""Offline tests for mcp_servers/college_cpm.py using a temp SQLite DB."""

import pytest


# ── Generic tools ──


async def test_list_tables_returns_all_tables(college_tools):
    result = await college_tools["list_tables"]()
    tables = result.structured_content["tables"]
    expected = {
        "colleges", "students", "student_fees",
        "university_results", "college_exams",
        "faculty", "staff", "departments",
    }
    assert expected.issubset(set(tables))
    assert result.structured_content["count"] == len(tables)


async def test_describe_table_colleges(college_tools):
    result = await college_tools["describe_table"](table_name="colleges")
    assert result.structured_content["table"] == "colleges"
    cols = {c["name"] for c in result.structured_content["columns"]}
    assert "college_id" in cols
    assert "college_name" in cols


async def test_describe_table_unknown_returns_error(college_tools):
    result = await college_tools["describe_table"](table_name="nope")
    assert "Unknown table" in result.content[0].text
    assert result.structured_content is None


async def test_read_query_returns_expected_rows(college_tools):
    result = await college_tools["read_query"](
        sql="SELECT college_id, college_name FROM colleges ORDER BY college_id",
        limit=10,
    )
    sc = result.structured_content
    assert sc["row_count"] == 2
    assert sc["truncated"] is False
    assert sc["rows"][0]["college_id"] == "C001"


async def test_read_query_rejects_non_select(college_tools):
    result = await college_tools["read_query"](sql="DELETE FROM colleges")
    assert "Invalid query" in result.content[0].text
    assert result.structured_content is None


async def test_read_query_rejects_hidden_drop(college_tools):
    result = await college_tools["read_query"](
        sql="SELECT * FROM colleges; DROP TABLE students"
    )
    assert "Forbidden keyword" in result.content[0].text


async def test_read_query_invalid_table(college_tools):
    result = await college_tools["read_query"](
        sql="SELECT * FROM no_such_table"
    )
    assert "Query execution failed" in result.content[0].text


# ── Domain tools ──


async def test_list_colleges_filter_city(college_tools):
    result = await college_tools["list_colleges"](city="Mumbai")
    sc = result.structured_content
    assert sc["count"] == 1
    assert sc["colleges"][0]["college_name"] == "Test Engineering College"


async def test_list_colleges_no_filter(college_tools):
    result = await college_tools["list_colleges"]()
    assert result.structured_content["count"] == 2


async def test_student_profile_happy(college_tools):
    result = await college_tools["student_profile"](student_id="STU001")
    sc = result.structured_content
    assert sc["student_name"] == "Alice Sharma"
    assert sc["student_status"] == "Active"
    assert sc["payment_status"] == "Paid"
    assert sc["avg_university_pct"] == pytest.approx(81.75, abs=0.1)


async def test_student_profile_unknown_returns_error(college_tools):
    result = await college_tools["student_profile"](student_id="NOPE")
    assert "Student not found" in result.content[0].text
    assert result.structured_content is None


async def test_search_students_active(college_tools):
    result = await college_tools["search_students"](status="Active")
    assert result.structured_content["count"] == 2


async def test_search_students_by_name(college_tools):
    result = await college_tools["search_students"](name_like="Alice")
    sc = result.structured_content
    assert sc["count"] == 1
    assert sc["students"][0]["student_name"] == "Alice Sharma"


async def test_fee_defaulters_happy(college_tools):
    result = await college_tools["fee_defaulters"](
        min_outstanding=10000, limit=10
    )
    sc = result.structured_content
    # Bob (50000, Partial) and Carol (30000, Pending) qualify
    assert sc["count"] == 2
    names = {d["student_name"] for d in sc["defaulters"]}
    assert names == {"Bob Patel", "Carol Singh"}


async def test_fee_defaulters_sorted_desc(college_tools):
    result = await college_tools["fee_defaulters"](
        min_outstanding=10000, limit=10
    )
    outs = [
        d["outstanding_pending_fee"]
        for d in result.structured_content["defaulters"]
    ]
    assert outs == sorted(outs, reverse=True)


async def test_college_summary_happy(college_tools):
    result = await college_tools["college_summary"](college_id="C001")
    sc = result.structured_content
    assert sc["college_name"] == "Test Engineering College"
    assert sc["actual_students"] == 2
    assert sc["actual_faculty"] == 2
    assert sc["departments"] == 2


async def test_college_summary_unknown_returns_error(college_tools):
    result = await college_tools["college_summary"](college_id="NOPE")
    assert "College not found" in result.content[0].text
    assert result.structured_content is None


async def test_list_sources(college_tools):
    result = await college_tools["list_sources"]()
    sc = result.structured_content
    assert sc["count"] == 1
    assert sc["sources"][0]["id"] == "college_main"