"""
Pydantic models and markdown renderers for the College Info MCP server.

Design mirrors model/stock_models.py:
- Models are pure data
- Renderers are pure functions: model → markdown string
- The server builds a model, passes it to the renderer for `content`
  and `model_dump(mode="json")` for `structured_content`
"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field, field_validator


# ════════════════════════════════════════════════════════════════
# Formatting helpers
# ════════════════════════════════════════════════════════════════


def format_inr(value: float | None) -> str:
    """Format a number as Indian Rupees. Returns 'N/A' for None."""
    if value is None:
        return "N/A"
    try:
        return f"₹{float(value):,.2f}"
    except (TypeError, ValueError):
        return "N/A"


def _pct(v: float | None, decimals: int = 2) -> str:
    """Format a percent value already expressed in percent units."""
    if v is None:
        return "N/A"
    try:
        return f"{float(v):.{decimals}f}%"
    except (TypeError, ValueError):
        return "N/A"


def _md_escape(v) -> str:
    """Escape pipe characters so values don't break markdown tables."""
    return str(v).replace("|", "\\|").replace("\n", " ")


def _strip_non_finite(obj):
    """Recursively replace NaN/Inf floats with None."""
    if isinstance(obj, dict):
        return {k: _strip_non_finite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_non_finite(v) for v in obj]
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


# ════════════════════════════════════════════════════════════════
# Base model
# ════════════════════════════════════════════════════════════════


class _SafeModel(BaseModel):
    """Base model that strips NaN/Inf and bytes on serialisation.

    SQLite doesn't normally return NaN, but a custom aggregate or
    a future data source could. This guarantees `model_dump` output
    is always JSON-safe.
    """

    def model_dump(self, **kwargs):
        return _strip_non_finite(super().model_dump(**kwargs))


# ════════════════════════════════════════════════════════════════
# Core models (moved from college_mcp.py, with nullability fixes)
# ════════════════════════════════════════════════════════════════


class CollegeResponse(_SafeModel):
    college_id: str
    college_name: str
    city: str
    state: str
    college_type: str = ""
    university_affiliation: str = ""
    total_students_registered: int = 0
    total_faculty_members: int = 0


class StudentResponse(_SafeModel):
    student_id: str
    student_name: str
    college_name: str

    course_enrolled: str | None = None
    current_semester: int | None = None
    student_status: str | None = None
    contact_number: str | None = None
    email_address: str | None = None

    failed_subjects: int = 0
    avg_university_pct: float | None = None
    ineligible_subjects: int = 0

    payment_status: str | None = None
    outstanding_pending_fee: float | None = None
    total_course_fee: float | None = None
    scholarship_amount: float | None = None
    fee_paid: float | None = None
    last_payment_date: str | None = None

    @field_validator("current_semester")
    @classmethod
    def sem_must_be_positive(cls, v):
        if v is not None and v < 1:
            raise ValueError("current_semester must be >= 1")
        return v


class FeeDefaulterResponse(_SafeModel):
    student_id: str
    student_name: str
    college_name: str
    course_enrolled: str | None = None
    outstanding_pending_fee: float
    payment_status: str | None = None
    last_payment_date: str | None = None


class CollegeSummaryResponse(_SafeModel):
    college_id: str
    college_name: str
    college_type: str = ""
    city: str
    state: str
    actual_students: int = 0
    actual_faculty: int = 0
    actual_staff: int = 0
    departments: int = 0
    total_fee_collected: float = 0.0
    total_outstanding: float = 0.0


# ════════════════════════════════════════════════════════════════
# Wrapper / auxiliary models
# ════════════════════════════════════════════════════════════════


class CollegeList(_SafeModel):
    count: int
    colleges: list[CollegeResponse]


class StudentSummary(_SafeModel):
    """Compact student row used by search_students."""
    student_id: str
    student_name: str
    college_name: str
    course_enrolled: str | None = None
    current_semester: int | None = None
    roll_number: str | None = None
    student_status: str | None = None


class StudentList(_SafeModel):
    count: int
    students: list[StudentSummary]


class FeeDefaulterList(_SafeModel):
    count: int
    min_outstanding: float
    defaulters: list[FeeDefaulterResponse]


class TableList(_SafeModel):
    count: int
    tables: list[str]


class TableColumn(_SafeModel):
    name: str
    type: str
    not_null: bool
    default: str | None = None
    primary_key: bool


class TableDescription(_SafeModel):
    table: str
    column_count: int
    columns: list[TableColumn]


class QueryResult(_SafeModel):
    row_count: int
    truncated: bool
    rows: list[dict]


class SourceInfo(_SafeModel):
    id: str
    description: str
    db_type: str
    read_only: bool


class SourcesList(_SafeModel):
    count: int
    sources: list[SourceInfo]


# ════════════════════════════════════════════════════════════════
# Markdown renderers
# ════════════════════════════════════════════════════════════════


def render_college_list(cl: CollegeList) -> str:
    """Markdown for `CollegeList`."""
    lines = [
        f"## Colleges ({cl.count} found)",
        "",
    ]
    if not cl.colleges:
        lines.append("_No colleges matched the filter._")
        return "\n".join(lines)
    lines += [
        "| ID | Name | City | State | Type | Students | Faculty |",
        "| --- | --- | --- | --- | --- | ---: | ---: |",
    ]
    for c in cl.colleges:
        lines.append(
            f"| {_md_escape(c.college_id)} | {_md_escape(c.college_name)} | "
            f"{_md_escape(c.city)} | {_md_escape(c.state)} | "
            f"{_md_escape(c.college_type)} | {c.total_students_registered} | "
            f"{c.total_faculty_members} |"
        )
    return "\n".join(lines)


def render_student_profile(s: StudentResponse) -> str:
    """Markdown for `StudentResponse`."""
    lines = [
        f"## Student: {s.student_name} ({s.student_id})",
        "",
        "### Identity",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| College | {_md_escape(s.college_name)} |",
        f"| Course | {_md_escape(s.course_enrolled or 'N/A')} |",
        f"| Semester | {s.current_semester if s.current_semester is not None else 'N/A'} |",
        f"| Status | {_md_escape(s.student_status or 'N/A')} |",
        f"| Contact | {_md_escape(s.contact_number or 'N/A')} |",
        f"| Email | {_md_escape(s.email_address or 'N/A')} |",
        "",
        "### Academic",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Failed subjects | {s.failed_subjects} |",
        f"| Average % | {_pct(s.avg_university_pct, 1)} |",
        f"| Ineligible subjects | {s.ineligible_subjects} |",
        "",
        "### Fees",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total course fee | {format_inr(s.total_course_fee)} |",
        f"| Scholarship | {format_inr(s.scholarship_amount)} |",
        f"| Paid | {format_inr(s.fee_paid)} |",
        f"| Outstanding | {format_inr(s.outstanding_pending_fee)} |",
        f"| Payment status | {_md_escape(s.payment_status or 'N/A')} |",
        f"| Last payment | {_md_escape(s.last_payment_date or 'N/A')} |",
    ]
    return "\n".join(lines)


def render_student_list(sl: StudentList) -> str:
    """Markdown for `StudentList`."""
    lines = [f"## Students ({sl.count} found)", ""]
    if not sl.students:
        lines.append("_No students matched the search._")
        return "\n".join(lines)
    lines += [
        "| ID | Name | College | Course | Sem | Roll | Status |",
        "| --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for s in sl.students:
        lines.append(
            f"| {_md_escape(s.student_id)} | {_md_escape(s.student_name)} | "
            f"{_md_escape(s.college_name)} | {_md_escape(s.course_enrolled or '')} | "
            f"{s.current_semester if s.current_semester is not None else ''} | "
            f"{_md_escape(s.roll_number or '')} | {_md_escape(s.student_status or '')} |"
        )
    return "\n".join(lines)


def render_fee_defaulters(fd: FeeDefaulterList) -> str:
    """Markdown for `FeeDefaulterList`."""
    lines = [
        f"## Fee Defaulters ({fd.count} found, outstanding ≥ "
        f"{format_inr(fd.min_outstanding)})",
        "",
    ]
    if not fd.defaulters:
        lines.append(
            "_No students match the threshold. "
            "Try lowering `min_outstanding`._"
        )
        return "\n".join(lines)
    lines += [
        "| ID | Name | College | Course | Outstanding | Status | Last Payment |",
        "| --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for d in fd.defaulters:
        lines.append(
            f"| {_md_escape(d.student_id)} | {_md_escape(d.student_name)} | "
            f"{_md_escape(d.college_name)} | {_md_escape(d.course_enrolled or '')} | "
            f"{format_inr(d.outstanding_pending_fee)} | "
            f"{_md_escape(d.payment_status or '')} | "
            f"{_md_escape(d.last_payment_date or '')} |"
        )
    return "\n".join(lines)


def render_college_summary(cs: CollegeSummaryResponse) -> str:
    """Markdown for `CollegeSummaryResponse`."""
    lines = [
        f"## {cs.college_name} ({cs.college_id})",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Type | {_md_escape(cs.college_type or 'N/A')} |",
        f"| Location | {_md_escape(cs.city)}, {_md_escape(cs.state)} |",
        f"| Students | {cs.actual_students} |",
        f"| Faculty | {cs.actual_faculty} |",
        f"| Staff | {cs.actual_staff} |",
        f"| Departments | {cs.departments} |",
        f"| Total fees collected | {format_inr(cs.total_fee_collected)} |",
        f"| Total outstanding | {format_inr(cs.total_outstanding)} |",
    ]
    return "\n".join(lines)


def render_table_list(tl: TableList) -> str:
    """Markdown for `TableList`."""
    lines = [f"## Tables ({tl.count} found)", ""]
    if not tl.tables:
        lines.append("_No tables in this database._")
        return "\n".join(lines)
    for t in tl.tables:
        lines.append(f"- `{t}`")
    return "\n".join(lines)


def render_table_description(td: TableDescription) -> str:
    """Markdown for `TableDescription`."""
    lines = [
        f"## Table: `{td.table}` ({td.column_count} columns)",
        "",
        "| Column | Type | Not Null | Default | PK |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in td.columns:
        lines.append(
            f"| {_md_escape(c.name)} | {_md_escape(c.type)} | "
            f"{'yes' if c.not_null else 'no'} | "
            f"{_md_escape(c.default) if c.default else ''} | "
            f"{'yes' if c.primary_key else 'no'} |"
        )
    return "\n".join(lines)


def render_query_result(qr: QueryResult) -> str:
    """Markdown for `QueryResult` — dynamic columns from first row."""
    lines = [
        "## Query Result",
        "",
        f"- **Rows returned:** {qr.row_count}",
        f"- **Truncated:** {'yes' if qr.truncated else 'no'}",
        "",
    ]
    if not qr.rows:
        lines.append("_No rows returned._")
        return "\n".join(lines)

    columns = list(qr.rows[0].keys())
    lines.append("| " + " | ".join(_md_escape(c) for c in columns) + " |")
    lines.append("| " + " | ".join("---" for _ in columns) + " |")
    for row in qr.rows:
        cells = [_md_escape(row.get(c, "")) for c in columns]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render_sources_list(sl: SourcesList) -> str:
    """Markdown for `SourcesList`."""
    lines = [f"## Configured Data Sources ({sl.count})", ""]
    lines += [
        "| ID | Description | DB Type | Read-Only |",
        "| --- | --- | --- | --- |",
    ]
    for s in sl.sources:
        lines.append(
            f"| {_md_escape(s.id)} | {_md_escape(s.description)} | "
            f"{_md_escape(s.db_type)} | {'yes' if s.read_only else 'no'} |"
        )
    return "\n".join(lines)