"""Pure unit tests for model/college_models.py."""

from model.college_models import (
    CollegeList,
    CollegeResponse,
    CollegeSummaryResponse,
    FeeDefaulterList,
    FeeDefaulterResponse,
    QueryResult,
    SourceInfo,
    SourcesList,
    StudentList,
    StudentResponse,
    StudentSummary,
    TableColumn,
    TableDescription,
    TableList,
    _md_escape,
    _strip_non_finite,
    format_inr,
    render_college_list,
    render_college_summary,
    render_fee_defaulters,
    render_query_result,
    render_sources_list,
    render_student_list,
    render_student_profile,
    render_table_description,
    render_table_list,
)


def test_format_inr_basic():
    assert format_inr(1000) == "₹1,000.00"
    assert format_inr(None) == "N/A"


def test_md_escape_pipe():
    assert _md_escape("a|b") == "a\\|b"


def test_md_escape_newline():
    assert _md_escape("line1\nline2") == "line1 line2"


def test_strip_non_finite_nested():
    data = {"a": float("nan"), "b": [1.0, float("inf")], "c": "ok"}
    cleaned = _strip_non_finite(data)
    assert cleaned["a"] is None
    assert cleaned["b"] == [1.0, None]
    assert cleaned["c"] == "ok"


def test_render_college_list_empty():
    cl = CollegeList(count=0, colleges=[])
    md = render_college_list(cl)
    assert "No colleges matched" in md


def test_render_college_list_happy():
    cl = CollegeList(
        count=1,
        colleges=[
            CollegeResponse(
                college_id="C001", college_name="Test College",
                city="Mumbai", state="Maharashtra",
                total_students_registered=100,
                total_faculty_members=20,
            )
        ],
    )
    md = render_college_list(cl)
    assert "Test College" in md
    assert "Mumbai" in md
    assert "100" in md


def test_render_student_profile_handles_null_fees():
    """A LEFT JOIN with no fee row → all fee fields None → renders N/A."""
    s = StudentResponse(
        student_id="STU001", student_name="Alice",
        college_name="Test College",
    )
    md = render_student_profile(s)
    assert "Alice" in md
    assert "N/A" in md


def test_render_fee_defaulters_empty():
    fd = FeeDefaulterList(count=0, min_outstanding=200.0, defaulters=[])
    md = render_fee_defaulters(fd)
    assert "No students match" in md


def test_render_fee_defaulters_happy():
    fd = FeeDefaulterList(
        count=1, min_outstanding=200.0,
        defaulters=[
            FeeDefaulterResponse(
                student_id="S1", student_name="Bob",
                college_name="Test College",
                outstanding_pending_fee=50000.0,
                payment_status="Partial",
            )
        ],
    )
    md = render_fee_defaulters(fd)
    assert "Bob" in md
    assert "₹50,000.00" in md


def test_render_query_result_empty():
    qr = QueryResult(row_count=0, truncated=False, rows=[])
    md = render_query_result(qr)
    assert "No rows returned" in md


def test_render_query_result_happy():
    qr = QueryResult(
        row_count=2, truncated=False,
        rows=[{"name": "A", "age": 30}, {"name": "B", "age": 25}],
    )
    md = render_query_result(qr)
    assert "| name | age |" in md
    assert "| A | 30 |" in md
    assert "| B | 25 |" in md


def test_render_table_description_happy():
    td = TableDescription(
        table="colleges", column_count=2,
        columns=[
            TableColumn(name="college_id", type="TEXT",
                        not_null=True, primary_key=True),
            TableColumn(name="city", type="TEXT",
                        not_null=False, primary_key=False),
        ],
    )
    md = render_table_description(td)
    assert "colleges" in md
    assert "college_id" in md
    assert "yes" in md


def test_render_sources_list_happy():
    sl = SourcesList(
        count=1,
        sources=[
            SourceInfo(id="college_main", description="Primary DB",
                       db_type="sqlite", read_only=True)
        ],
    )
    md = render_sources_list(sl)
    assert "college_main" in md
    assert "yes" in md


def test_render_student_list_happy():
    sl = StudentList(
        count=1,
        students=[
            StudentSummary(student_id="S1", student_name="Alice",
                           college_name="Test College",
                           course_enrolled="CS", current_semester=4,
                           roll_number="R001", student_status="Active")
        ],
    )
    md = render_student_list(sl)
    assert "Alice" in md
    assert "R001" in md


def test_render_college_summary_happy():
    cs = CollegeSummaryResponse(
        college_id="C001", college_name="Test Engineering College",
        college_type="Engineering", city="Mumbai", state="Maharashtra",
        actual_students=2, actual_faculty=2, actual_staff=1,
        departments=2, total_fee_collected=140000.0,
        total_outstanding=50000.0,
    )
    md = render_college_summary(cs)
    assert "Test Engineering College" in md
    assert "₹140,000.00" in md
    assert "₹50,000.00" in md


def test_render_table_list_happy():
    tl = TableList(count=2, tables=["colleges", "students"])
    md = render_table_list(tl)
    assert "`colleges`" in md
    assert "`students`" in md