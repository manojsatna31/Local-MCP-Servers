"""
College Info MCP Server - Refactored with Modern Python Tech
Read-only MCP server over college_university.db (loader schema)
Uses: FastMCP, aiosqlite (async), pydantic (validation)
"""

import os
import re
import sys
from pathlib import Path

# ── Project root discovery: must run BEFORE any project-local import ──
_SCRIPT = Path(__file__).resolve()
_PROJECT_ROOT = _SCRIPT.parent.parent  # .../Local-MCP-Severs
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# Now project-local imports are safe
# Third-party imports (order does not matter from here on)
from fastmcp import FastMCP

from logging_setup import get_logger

mcp = FastMCP("College Info Server")

logger = get_logger("college_mcp")

DB_PATH = os.getenv("COLLEGE_DB_PATH", "college_db/college_university.db")


MAX_ROWS = int(os.getenv("COLLEGE_MAX_ROWS", "200"))
FORBIDDEN = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "replace",
    "attach",
    "detach",
)
_FORBIDDEN_RE = re.compile(
    r"\b(" + "|".join(FORBIDDEN) + r")\b",
    re.IGNORECASE,
)


# ════════════════════════════════════════════════════════════════
# Pydantic Models for Type-Safe Responses
# ═════════════════════════════════════════════════════════════════

from pydantic import BaseModel, Field, field_validator


class CollegeResponse(BaseModel):
    college_id: str = Field(alias="college_id")
    college_name: str = Field(alias="college_name")
    city: str = Field(alias="city")
    state: str = Field(alias="state")
    college_type: str = Field(alias="college_type", default="")
    university_affiliation: str = Field(alias="university_affiliation", default="")
    total_students_registered: int = Field(alias="total_students_registered", default=0)
    total_faculty_members: int = Field(alias="total_faculty_members", default=0)

    model_config = {"populate_by_name": True, "use_enum_values": True}


class StudentResponse(BaseModel):
    student_id: str = Field(alias="student_id")
    student_name: str = Field(alias="student_name")
    college_name: str = Field(alias="college_name")
    course_enrolled: str = Field(alias="course_enrolled", default="")
    current_semester: int = Field(alias="current_semester", default=1)
    student_status: str = Field(alias="student_status", default="Active")
    contact_number: str = Field(alias="contact_number", default="")
    email_address: str = Field(alias="email_address", default="")

    failed_subjects: int = Field(alias="failed_subjects", default=0)
    avg_university_pct: float = Field(alias="avg_university_pct", default=0.0)
    ineligible_subjects: int = Field(alias="ineligible_subjects", default=0)

    payment_status: str = Field(alias="payment_status", default="")
    outstanding_pending_fee: float = Field(alias="outstanding_pending_fee", default=0.0)
    total_course_fee: float = Field(alias="total_course_fee", default=0.0)
    scholarship_amount: float = Field(alias="scholarship_amount", default=0.0)
    fee_paid: float = Field(alias="fee_paid", default=0.0)
    last_payment_date: str = Field(alias="last_payment_date", default="")

    @field_validator("current_semester")
    def sem_must_be_positive(cls, v):
        if v < 1:
            raise ValueError("current_semester must be >= 1")
        return v

    @field_validator("avg_university_pct", mode="before")
    @classmethod
    def _avg_pct_none_to_zero(cls, v):
        """Convert NULL avg_university_pct to 0.0 for students without results."""
        if v is None:
            return 0.0
        return v

    model_config = {"populate_by_name": True}


class FeeDefaulterResponse(BaseModel):
    student_id: str = Field(alias="student_id")
    student_name: str = Field(alias="student_name")
    college_name: str = Field(alias="college_name")
    course_enrolled: str = Field(alias="course_enrolled", default="")
    outstanding_pending_fee: float = Field(alias="outstanding_pending_fee")
    payment_status: str = Field(alias="payment_status", default="")
    last_payment_date: str = Field(alias="last_payment_date", default="")

    model_config = {"populate_by_name": True}


class CollegeSummaryResponse(BaseModel):
    college_id: str = Field(alias="college_id")
    college_name: str = Field(alias="college_name")
    college_type: str = Field(alias="college_type", default="")
    city: str = Field(alias="city")
    state: str = Field(alias="state")
    actual_students: int = Field(alias="actual_students", default=0)
    actual_faculty: int = Field(alias="actual_faculty", default=0)
    actual_staff: int = Field(alias="actual_staff", default=0)
    departments: int = Field(alias="departments", default=0)
    total_fee_collected: float = Field(alias="total_fee_collected", default=0.0)
    total_outstanding: float = Field(alias="total_outstanding", default=0.0)

    model_config = {"populate_by_name": True}


# ════════════════════════════════════════════════════════════════
# Async Database Layer
# ═════════════════════════════════════════════════════════════════

import aiosqlite


class DataSource:
    """Represents a configured data source with async support."""

    def __init__(
        self,
        id: str,
        description: str,
        db_type: str,
        connection: str,
        read_only: bool = True,
        schemas: list | None = None,
    ):
        self.id = id
        self.description = description
        self.db_type = db_type
        self.connection = connection
        self.read_only = read_only
        self.schemas = schemas


SOURCES: dict[str, DataSource] = {
    "college_main": DataSource(
        id="college_main",
        description="Primary college/university operational database",
        db_type="sqlite",
        connection=str(DB_PATH),
    ),
    # Future: "fees_archive": DataSource(...),
    # Future: "analytics_pg": DataSource(db_type="postgres", connection="postgresql://..."),
}


async def get_async_connection(source_id: str = "college_main"):
    """Open an async read-only database connection."""
    src = SOURCES[source_id]
    if src.db_type == "sqlite":
        conn = await aiosqlite.connect(src.connection)
        conn.row_factory = aiosqlite.Row
        if src.read_only:
            await conn.execute_fetchall("PRAGMA query_only = ON")
        return conn
    elif src.db_type == "postgres":
        raise NotImplementedError("PostgreSQL source not implemented yet")
    else:
        raise NotImplementedError(f"Unsupported database type: {src.db_type}")


async def validate_select_async(sql: str) -> str:
    """Validate and normalize a SQL statement before it is executed."""
    low = sql.strip().lower()
    if not low.startswith("select"):
        raise ValueError("Only SELECT statements are allowed.")
    if _FORBIDDEN_RE.search(sql):
        raise ValueError(f"Forbidden keyword found in SQL: {sql}")
    return sql.strip()


# ════════════════════════════════════════════════════════════════
# Shared Utility Functions
# ═════════════════════════════════════════════════════════════════


def format_inr(value: float) -> str:
    """Format a number as Indian Rupees."""
    if value is None:
        return "N/A"
    return f"₹{value:,.2f}"


def _fmt_pct(value) -> str:
    """Format a fractional value as percent string."""
    if value is None:
        return "N/A"
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "N/A"


# ════════════════════════════════════════════════════════════════
# Generic Async Tools
# ═════════════════════════════════════════════════════════════════


@mcp.tool()
async def list_tables(source: str = "college_main") -> list[str]:
    """List the available tables in a configured college database (async)."""
    logger.debug("list_tables called", extra={"source": source})
    conn = await get_async_connection(source)
    try:
        rows = list(
            await conn.execute_fetchall(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        )
        table_names = [r["name"] for r in rows]
        logger.info(
            "list_tables completed",
            extra={"source": source, "table_count": len(table_names)},
        )
        return table_names
    finally:
        await conn.close()


@mcp.tool()
async def describe_table(table_name: str, source: str = "college_main") -> dict:
    """Describe the columns and constraints of a database table (async)."""
    logger.debug("describe_table called", extra={"table": table_name, "source": source})
    conn = await get_async_connection(source)
    try:
        # Verify table exists
        tables = [
            r["name"]
            for r in await conn.execute_fetchall(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        ]
        if table_name not in tables:
            raise ValueError(f"Unknown table: {table_name}. Available: {tables}")
        cols = await conn.execute_fetchall(f"PRAGMA table_info({table_name})")
        result = {
            "table": table_name,
            "columns": [
                {
                    "name": c["name"],
                    "type": c["type"],
                    "not_null": bool(c["notnull"]),
                    "default": c["dflt_value"],
                    "primary_key": bool(c["pk"]),
                }
                for c in cols
            ],
        }
        logger.info(
            "describe_table completed",
            extra={"table": table_name, "column_count": len(result["columns"])},
        )
        return result
    finally:
        await conn.close()


@mcp.tool()
async def read_query(sql: str, limit: int = 50, source: str = "college_main") -> dict:
    """Execute a read-only SELECT query and return a bounded result set (async)."""
    sql = await validate_select_async(sql)
    limit = min(max(1, limit), MAX_ROWS)
    logger.debug(
        "read_query called",
        extra={"source": source, "limit": limit, "sql_length": len(sql)},
    )
    conn = await get_async_connection(source)
    try:
        all_rows = list(await conn.execute_fetchall(sql))
        truncated = len(all_rows) > limit
        all_rows = all_rows[:limit]
        rows_dict = [dict(r) for r in all_rows]
        result = {
            "row_count": len(rows_dict),
            "truncated": truncated,
            "rows": rows_dict,
        }
        logger.info(
            "read_query completed",
            extra={
                "source": source,
                "row_count": len(rows_dict),
                "truncated": truncated,
            },
        )
        return result
    finally:
        await conn.close()


# ════════════════════════════════════════════════════════════════
# Domain Tools (Async + pydantic Models)
# ═════════════════════════════════════════════════════════════════


@mcp.tool()
async def list_colleges(
    city: str = "",
    college_type: str = "",
    limit: int = 20,
    source: str = "college_main",
) -> list[CollegeResponse]:
    """List colleges, with optional city and college-type filters (async, pydantic)."""
    logger.debug(
        "list_colleges called",
        extra={
            "source": source,
            "city": bool(city),
            "college_type": bool(college_type),
            "limit": limit,
        },
    )
    q = """SELECT college_id, college_name, city, state, college_type,
                  university_affiliation, total_students_registered,
                  total_faculty_members
           FROM colleges WHERE 1=1"""
    params = []
    if city:
        q += " AND city LIKE ?"
        params.append(f"%{city}%")
    if college_type:
        q += " AND college_type LIKE ?"
        params.append(f"%{college_type}%")
    q += " ORDER BY total_students_registered DESC LIMIT ?"
    params.append(limit)
    conn = await get_async_connection(source)
    try:
        rows = await conn.execute_fetchall(q, params)
        result = [CollegeResponse.model_validate(dict(r)) for r in rows]
        logger.info(
            "list_colleges completed",
            extra={"source": source, "college_count": len(result)},
        )
        return result
    finally:
        await conn.close()


@mcp.tool()
async def student_profile(
    student_id: str, source: str = "college_main"
) -> StudentResponse | dict:
    """Return a student's profile, fee summary, and academic counts (async)."""
    logger.debug(
        "student_profile called", extra={"student_id": student_id, "source": source}
    )
    conn = await get_async_connection(source)
    try:
        rows = list(
            await conn.execute_fetchall(
                """
            SELECT s.student_id, s.student_name, s.college_name, s.course_enrolled,
                   s.current_semester, s.student_status, s.contact_number, s.email_address,
                   c.college_type, c.university_affiliation,
                   f.total_course_fee, f.scholarship_amount, f.fee_paid,
                   f.outstanding_pending_fee, f.payment_status,
                   (SELECT COUNT(*) FROM university_results r
                    WHERE r.student_id = s.student_id AND r.pass_fail_status = 'Fail') AS failed_subjects,
                   (SELECT ROUND(AVG(percentage),1) FROM university_results r
                    WHERE r.student_id = s.student_id) AS avg_university_pct,
                   (SELECT COUNT(*) FROM college_exams ce
                    WHERE ce.student_id = s.student_id AND ce.eligibility_status = 'Not Eligible') AS ineligible_subjects
            FROM students s
            LEFT JOIN colleges c ON c.college_id = s.college_id
            LEFT JOIN student_fees f ON f.student_id = s.student_id
            WHERE s.student_id = ?
        """,
                (student_id,),
            )
        )
        if not rows:
            logger.info(
                "student_profile not found",
                extra={"student_id": student_id, "source": source},
            )
            return {"error": f"Student not found: {student_id}"}
        result = StudentResponse.model_validate(dict(rows[0]))
        logger.info(
            "student_profile completed",
            extra={"student_id": student_id, "source": source, "found": True},
        )
        return result
    finally:
        await conn.close()


@mcp.tool()
async def search_students(
    name_like: str = "",
    college_id: str = "",
    course: str = "",
    status: str = "Active",
    limit: int = 20,
    source: str = "college_main",
) -> list[dict]:
    """Search for students using name, college, course, and status filters (async)."""
    logger.debug(
        "search_students called",
        extra={
            "source": source,
            "name_like": bool(name_like),
            "college_id": bool(college_id),
            "course": bool(course),
            "status": status,
            "limit": limit,
        },
    )
    q = """SELECT student_id, student_name, college_name, course_enrolled,
                  current_semester, roll_number, student_status
           FROM students WHERE 1=1"""
    params: list = []
    if status:
        q += " AND student_status = ?"
        params.append(status)
    if name_like:
        q += " AND student_name LIKE ?"
        params.append(f"%{name_like}%")
    if college_id:
        q += " AND college_id = ?"
        params.append(college_id)
    if course:
        q += " AND course_enrolled LIKE ?"
        params.append(f"%{course}%")
    q += " LIMIT ?"
    params.append(limit)

    conn = await get_async_connection(source)
    try:
        rows = await conn.execute_fetchall(q, params)
        result = [dict(r) for r in rows]
        logger.info(
            "search_students completed",
            extra={"source": source, "result_count": len(result)},
        )
        return result
    finally:
        await conn.close()


@mcp.tool()
async def fee_defaulters(
    min_outstanding: int = 200, limit: int = 20, source: str = "college_main"
) -> list[FeeDefaulterResponse]:
    """List students whose outstanding fees meet a minimum threshold (async)."""
    logger.debug(
        "fee_defaulters called",
        extra={"source": source, "min_outstanding": min_outstanding, "limit": limit},
    )
    conn = await get_async_connection(source)
    try:
        rows = await conn.execute_fetchall(
            """
            SELECT f.student_id, f.student_name, f.college_name, f.course_enrolled,
                   f.total_course_fee, f.scholarship_amount, f.fee_paid,
                   f.outstanding_pending_fee, f.payment_status, f.last_payment_date
            FROM student_fees f
            WHERE f.outstanding_pending_fee >= ?
              AND f.payment_status IN ('Partial','Pending')
            ORDER BY f.outstanding_pending_fee DESC LIMIT ?
        """,
            (min_outstanding, limit),
        )
        result = [FeeDefaulterResponse.model_validate(dict(r)) for r in rows]
        logger.info(
            "fee_defaulters completed",
            extra={"source": source, "defaulter_count": len(result)},
        )
        return result
    finally:
        await conn.close()


@mcp.tool()
async def college_summary(
    college_id: str, source: str = "college_main"
) -> CollegeSummaryResponse | dict:
    """Summarize students, staff, departments, and fee totals for a college (async)."""
    logger.debug(
        "college_summary called", extra={"college_id": college_id, "source": source}
    )
    conn = await get_async_connection(source)
    try:
        rows = await conn.execute_fetchall(
            """
            SELECT c.college_id, c.college_name, c.college_type, c.city, c.state,
                   (SELECT COUNT(*) FROM students s WHERE s.college_id = c.college_id) AS actual_students,
                   (SELECT COUNT(*) FROM faculty f WHERE f.college_id = c.college_id) AS actual_faculty,
                   (SELECT COUNT(*) FROM staff st WHERE st.college_id = c.college_id) AS actual_staff,
                   (SELECT COUNT(*) FROM departments d WHERE d.college_id = c.college_id) AS departments,
                   (SELECT COALESCE(SUM(fee_paid),0) FROM student_fees sf WHERE sf.college_id = c.college_id) AS total_fee_collected,
                   (SELECT COALESCE(SUM(outstanding_pending_fee),0) FROM student_fees sf WHERE sf.college_id = c.college_id) AS total_outstanding
            FROM colleges c WHERE c.college_id = ?
        """,
            (college_id,),
        )
        if not rows:
            logger.info(
                "college_summary not found",
                extra={"college_id": college_id, "source": source},
            )
            return {"error": f"College not found: {college_id}"}
        result = CollegeSummaryResponse.model_validate(dict(next(iter(rows))))
        logger.info(
            "college_summary completed",
            extra={"college_id": college_id, "source": source, "found": True},
        )
        return result
    finally:
        await conn.close()


@mcp.tool()
async def list_sources() -> list[dict]:
    """List every configured data source and its access properties (async)."""
    logger.debug("list_sources called")
    result = [
        {
            "id": s.id,
            "description": s.description,
            "db_type": s.db_type,
            "read_only": s.read_only,
        }
        for s in SOURCES.values()
    ]
    logger.info("list_sources completed", extra={"source_count": len(result)})
    return result


# ════════════════════════════════════════════════════════════════
# Resources
# ════════════════════════════════════════════════════════════════


@mcp.resource("datasources://overview")
def sources_overview() -> str:
    """Format an overview of configured data sources for MCP clients."""
    lines = ["CONFIGURED DATA SOURCES:"]
    for s in SOURCES.values():
        lines.append(
            f"- {s.id}: {s.description} ({s.db_type}, read_only={s.read_only})"
        )
    return "\n".join(lines)


# --- full schema as Markdown --- #
@mcp.resource("schema://college_db")
async def college_db_schema() -> str:
    """Full schema of the default college database, as Markdown.

    An LLM reads this once to know which tables/columns exist and can
    then craft accurate `read_query` calls without trial and error.
    """
    conn = await get_async_connection("college_main")
    try:
        tables = await conn.execute_fetchall(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        lines = ["# College DB schema", ""]
        for t in tables:
            tname = t["name"]
            cols = await conn.execute_fetchall(f"PRAGMA table_info({tname})")
            lines.append(f"## {tname}")
            lines.append("")
            lines.append("| column | type | not null | pk |")
            lines.append("| --- | --- | --- | --- |")
            for c in cols:
                lines.append(
                    f"| {c['name']} | {c['type']} | "
                    f"{'yes' if c['notnull'] else 'no'} | "
                    f"{'yes' if c['pk'] else 'no'} |"
                )
            lines.append("")
        return "\n".join(lines)
    finally:
        await conn.close()


# --- schema for one table (templated) --- #
@mcp.resource("schema://table/{table_name}")
async def table_schema(table_name: str) -> str:
    """Schema of a single table, as Markdown. URI: schema://table/students"""
    conn = await get_async_connection("college_main")
    try:
        exists = await conn.execute_fetchall(
            "SELECT name FROM sqlite_master WHERE type='table' AND name = ?",
            (table_name,),
        )
        if not exists:
            return f"# Table not found: {table_name}"
        cols = await conn.execute_fetchall(f"PRAGMA table_info({table_name})")
        lines = [
            f"# Table: {table_name}",
            "",
            "| column | type | not null | default | pk |",
            "| --- | --- | --- | --- | --- |",
        ]
        for c in cols:
            lines.append(
                f"| {c['name']} | {c['type']} | "
                f"{'yes' if c['notnull'] else 'no'} | "
                f"{c['dflt_value'] or ''} | "
                f"{'yes' if c['pk'] else 'no'} |"
            )
        return "\n".join(lines)
    finally:
        await conn.close()


# --- row counts / stats --- #
@mcp.resource("stats://college_db")
async def college_db_stats() -> str:
    """Row counts for every table — useful as a quick sanity check."""
    conn = await get_async_connection("college_main")
    try:
        tables = await conn.execute_fetchall(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        lines = ["# College DB row counts", ""]
        for t in tables:
            tname = t["name"]
            cursor = await conn.execute(f"SELECT COUNT(*) AS n FROM {tname}")
            n = await cursor.fetchone()
            lines.append(f"- **{tname}**: {n['n'] if n is not None else 0} rows")
        return "\n".join(lines)
    finally:
        await conn.close()


# --- complete tool catalog (static) --- #
@mcp.resource("catalog://tools")
def tool_catalog() -> str:
    """List of every tool on this server with arguments and purpose."""
    return """# College Info MCP — tools

| Tool | Purpose | Required | Optional |
| --- | --- | --- | --- |
| list_colleges | Filter colleges | — | city, college_type, limit, source |
| student_profile | Student + fee + academic summary | student_id | source |
| search_students | Search students | — | name_like, college_id, course, status, limit, source |
| fee_defaulters | Outstanding fee ≥ threshold | — | min_outstanding, limit, source |
| college_summary | Per-college totals | college_id | source |
| list_tables | Available tables | — | source |
| describe_table | Columns & constraints | table_name | source |
| read_query | Bounded SELECT | sql | limit, source |
| list_sources | Configured data sources | — | — |

Notes:
- read_query accepts SELECT only, capped by COLLEGE_MAX_ROWS.
- All tools accept source=college_main (the only source today).
"""


# --- list of all colleges --- #
@mcp.resource("colleges://all")
async def all_colleges() -> str:
    """Full list of colleges, as a Markdown table."""
    conn = await get_async_connection("college_main")
    try:
        rows = await conn.execute_fetchall(
            """SELECT college_id, college_name, city, state, college_type,
                      total_students_registered
               FROM colleges ORDER BY college_name"""
        )
        lines = [
            "# Colleges",
            "",
            "| id | name | city | state | type | students |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in rows:
            lines.append(
                f"| {r['college_id']} | {r['college_name']} | {r['city']} | "
                f"{r['state']} | {r['college_type'] or ''} | "
                f"{r['total_students_registered'] or 0} |"
            )
        return "\n".join(lines)
    finally:
        await conn.close()


# ════════════════════════════════════════════════════════════════
# Prompts
# ════════════════════════════════════════════════════════════════


@mcp.prompt()
def find_colleges(city: str = "", college_type: str = "") -> str:
    """Reusable prompt: guide a user to colleges matching a filter.

    :param city: optional city filter
    :param college_type: optional college type (Engineering, Arts, …)
    """
    where = []
    if city:
        where.append(f"in **{city}**")
    if college_type:
        where.append(f"of type **{college_type}**")
    qualifier = " ".join(where) or "of any type anywhere in the dataset"

    return f"""You are helping a user find colleges {qualifier}.

Use the `college-info` MCP server. Work like this:

1. Call `list_colleges` with the appropriate filters (city / college_type / limit).
2. If the result is empty, try a looser filter (e.g. drop city) and say so.
3. For each of the top 3 results, call `college_summary` to get
   actual student/faculty/staff counts, department count, and fee totals.
4. Present a Markdown table sorted by student count (descending), with
   columns: id, name, city, state, type, students, faculty, departments,
   total fees collected, total outstanding.

Do not invent numbers. If a tool returns an error, report it verbatim and stop.
"""


@mcp.prompt()
def analyze_student(student_id: str) -> str:
    """Reusable prompt: deep-dive one student's academic and fee status."""
    return f"""Analyze student `{student_id}` using the `college-info` MCP server.

Steps:

1. Call `student_profile` with student_id=`{student_id}`.
2. Call `search_students` with the same id (name_like) to cross-check
   identity fields. If the two disagree, report the discrepancy.
3. Call `read_query` to pull that student's most recent 5 exam results:

   SELECT * FROM university_results
   WHERE student_id = '{student_id}'
   ORDER BY 1 DESC LIMIT 5

4. Summarize as:

   ### Academic
   - current semester, course, status
   - failed subjects, avg percentage, ineligible subjects
   - 1–2 sentence interpretation (e.g. “consistent B-grade profile”)

   ### Fees
   - total course fee, scholarship, paid, outstanding, payment status
   - is outstanding > 0 and status in (Partial, Pending)? Flag as “at risk”.

   ### Recommendation
   - one actionable next step (e.g. “schedule a fee review”)

Never fabricate values; every number must come from a tool call.
"""


@mcp.prompt()
def audit_fee_defaulters(min_outstanding: int = 20000, limit: int = 20) -> str:
    """Reusable prompt: structured fee-defaulters audit."""
    return f"""Produce a fee-defaulters audit from the `college-info` server.

1. Call `fee_defaulters` with `min_outstanding={min_outstanding}`, `limit={limit}`.
2. For each returned student, call `college_summary` for their college to
   get the *college-level* context (total outstanding across the college).
3. Present:

   ### Top defaulters (outstanding ≥ ₹{min_outstanding:,})
   A Markdown table with columns: student_id, name, college, course,
   outstanding, status, last payment date. Sort by outstanding descending.

   ### Concentration by college
   A second table: college → number of defaulters → sum of outstanding.

   ### Observations
   3–5 bullet points: which colleges dominate, how many have no
   last_payment_date, any unusually large individual balances.

4. If `fee_defaulters` returns zero rows, say so explicitly and suggest
   lowering `min_outstanding`.
"""


@mcp.prompt()
def compare_colleges(college_a: str, college_b: str) -> str:
    """Reusable prompt: side-by-side comparison of two colleges."""
    return f"""Compare colleges `{college_a}` and `{college_b}` using the `college-info` MCP server.

Steps:

1. Call `college_summary` for each college.
2. Call `list_colleges` with the matching name to confirm identity.
3. Present a single Markdown table:

   | metric | {college_a} | {college_b} |
   | --- | --- | --- |
   | name | … | … |
   | city / state | … | … |
   | students | … | … |
   | faculty | … | … |
   | staff | … | … |
   | departments | … | … |
   | total fees collected | … | … |
   | total outstanding | … | … |

4. Then add a short *Verdict* (2–3 sentences): which is larger, which has
   more outstanding fee pressure, and any other notable difference the
   data supports.

If either college is not found, name the missing one and stop — do not
substitute a different college.
"""


# ════════════════════════════════════════════════════════════════
# Server Entry Point
# ═════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    mcp.run()
