"""
College Info MCP Server - Refactored with Modern Python Tech
Read-only MCP server over college_university.db (loader schema)
Uses: FastMCP, aiosqlite (async), pydantic (validation)

Option B: every tool returns ToolResult with:
  - content: markdown
  - structured_content: typed JSON
"""

import os
import re
import sys
from pathlib import Path

# ── Project root discovery: must run BEFORE any project-local import ──
_SCRIPT = Path(__file__).resolve()
_PROJECT_ROOT = _SCRIPT.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# DB_PATH = os.getenv("COLLEGE_DB_PATH", "college_db/college_university.db")
_raw_db = os.getenv("COLLEGE_DB_PATH", "college_db/college_university.db")
_db_p = Path(_raw_db)
DB_PATH = _db_p if _db_p.is_absolute() else (_PROJECT_ROOT / _db_p).resolve()


from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp.types import TextContent

from logging_setup import get_logger

logger = get_logger("college_mcp")

logger.debug(f"DB_PATH:{DB_PATH}")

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

mcp = FastMCP("College Info Server")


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
# Async Database Layer
# ════════════════════════════════════════════════════════════════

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
# Helpers
# ════════════════════════════════════════════════════════════════


def _error_result(message: str) -> ToolResult:
    """A ToolResult for a hard failure (no structured_content)."""
    return ToolResult(content=[TextContent(type="text", text=message)])


# ════════════════════════════════════════════════════════════════
# Generic Async Tools
# ════════════════════════════════════════════════════════════════


@mcp.tool()
async def list_tables(source: str = "college_main") -> ToolResult:
    """List the available tables in a configured college database (async)."""
    source = source.strip()
    logger.debug("list_tables called", extra={"source": source})
    try:
        conn = await get_async_connection(source)
        try:
            rows = list(
                await conn.execute_fetchall(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            )
            names = [r["name"] for r in rows]
        finally:
            await conn.close()
    except Exception as e:
        logger.exception("list_tables failed", extra={"source": source})
        return _error_result(f"**Could not connect to database:** {e}")

    result = TableList(count=len(names), tables=names)
    logger.info(
        "list_tables completed",
        extra={"source": source, "table_count": len(names)},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_table_list(result))],
        structured_content=result.model_dump(mode="json"),
    )


@mcp.tool()
async def describe_table(table_name: str, source: str = "college_main") -> ToolResult:
    """Describe the columns and constraints of a database table (async)."""
    table_name = table_name.strip()
    source = source.strip()
    logger.debug("describe_table called", extra={"table": table_name, "source": source})
    try:
        conn = await get_async_connection(source)
        try:
            tables = [
                r["name"]
                for r in await conn.execute_fetchall(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            ]
            if table_name.strip() not in tables:
                return _error_result(
                    f"**Unknown table `{table_name}`.**\n\n"
                    f"Available tables: {', '.join(f'`{t}`' for t in sorted(tables))}"
                )
            cols = await conn.execute_fetchall(f"PRAGMA table_info({table_name})")
            columns = [
                TableColumn(
                    name=c["name"],
                    type=c["type"] or "",
                    not_null=bool(c["notnull"]),
                    default=c["dflt_value"],
                    primary_key=bool(c["pk"]),
                )
                for c in cols
            ]
        finally:
            await conn.close()
    except Exception as e:
        logger.exception(
            "describe_table failed", extra={"table": table_name, "source": source}
        )
        return _error_result(f"**Error describing table:** {e}")

    result = TableDescription(
        table=table_name, column_count=len(columns), columns=columns
    )
    logger.info(
        "describe_table completed",
        extra={"table": table_name, "column_count": len(columns)},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_table_description(result))],
        structured_content=result.model_dump(mode="json"),
    )


@mcp.tool()
async def read_query(
    sql: str, limit: int = 50, source: str = "college_main"
) -> ToolResult:
    """Execute a read-only SELECT query and return a bounded result set (async)."""
    source = source.strip()
    try:
        sql = await validate_select_async(sql)
    except ValueError as e:
        return _error_result(f"**Invalid query:** {e}")

    limit = min(max(1, limit), MAX_ROWS)
    logger.debug(
        "read_query called",
        extra={"source": source, "limit": limit, "sql_length": len(sql)},
    )
    try:
        conn = await get_async_connection(source)
        try:
            all_rows = list(await conn.execute_fetchall(sql))
        finally:
            await conn.close()
    except Exception as e:
        logger.exception("read_query failed", extra={"source": source})
        return _error_result(f"**Query execution failed:** {e}")

    truncated = len(all_rows) > limit
    all_rows = all_rows[:limit]
    rows_dict = [dict(r) for r in all_rows]

    result = QueryResult(row_count=len(rows_dict), truncated=truncated, rows=rows_dict)
    logger.info(
        "read_query completed",
        extra={"source": source, "row_count": len(rows_dict), "truncated": truncated},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_query_result(result))],
        structured_content=result.model_dump(mode="json"),
    )


# ════════════════════════════════════════════════════════════════
# Domain Tools
# ════════════════════════════════════════════════════════════════


@mcp.tool()
async def list_colleges(
    city: str = "",
    college_type: str = "",
    limit: int = 20,
    source: str = "college_main",
) -> ToolResult:
    """List colleges, with optional city and college-type filters (async)."""
    city = city.strip()
    college_type = college_type.strip()
    source = source.strip()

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
    params: list = []
    if city:
        q += " AND city LIKE ?"
        params.append(f"%{city}%")
    if college_type:
        q += " AND college_type LIKE ?"
        params.append(f"%{college_type.strip()}%")
    q += " ORDER BY total_students_registered DESC LIMIT ?"
    params.append(limit)

    try:
        conn = await get_async_connection(source)
        try:
            rows = await conn.execute_fetchall(q, params)
        finally:
            await conn.close()
    except Exception as e:
        logger.exception("list_colleges failed", extra={"source": source})
        return _error_result(f"**Could not query colleges:** {e}")

    colleges = [CollegeResponse.model_validate(dict(r)) for r in rows]
    result = CollegeList(count=len(colleges), colleges=colleges)
    logger.info(
        "list_colleges completed",
        extra={"source": source, "college_count": len(colleges)},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_college_list(result))],
        structured_content=result.model_dump(mode="json"),
    )


@mcp.tool()
async def student_profile(student_id: str, source: str = "college_main") -> ToolResult:
    """Return a student's profile, fee summary, and academic counts (async)."""
    student_id = student_id.strip()
    source = source.strip()
    logger.debug(
        "student_profile called", extra={"student_id": student_id, "source": source}
    )
    try:
        conn = await get_async_connection(source)
        try:
            rows = list(
                await conn.execute_fetchall(
                    """
                    SELECT s.student_id, s.student_name, s.college_name,
                           s.course_enrolled, s.current_semester, s.student_status,
                           s.contact_number, s.email_address,
                           f.total_course_fee, f.scholarship_amount, f.fee_paid,
                           f.outstanding_pending_fee, f.payment_status,
                           f.last_payment_date,
                           (SELECT COUNT(*) FROM university_results r
                            WHERE r.student_id = s.student_id
                              AND r.pass_fail_status = 'Fail') AS failed_subjects,
                           (SELECT ROUND(AVG(percentage), 1) FROM university_results r
                            WHERE r.student_id = s.student_id) AS avg_university_pct,
                           (SELECT COUNT(*) FROM college_exams ce
                            WHERE ce.student_id = s.student_id
                              AND ce.eligibility_status = 'Not Eligible')
                                AS ineligible_subjects
                    FROM students s
                    LEFT JOIN student_fees f ON f.student_id = s.student_id
                    WHERE s.student_id = ?
                    """,
                    (student_id,),
                )
            )
        finally:
            await conn.close()
    except Exception as e:
        logger.exception(
            "student_profile failed",
            extra={"student_id": student_id, "source": source},
        )
        return _error_result(f"**Could not query student:** {e}")

    row = next(iter(rows), None)
    if row is None:
        logger.info(
            "student_profile not found",
            extra={"student_id": student_id, "source": source},
        )
        return _error_result(f"**Student not found:** `{student_id}`")

    profile = StudentResponse.model_validate(dict(rows[0]))
    logger.info(
        "student_profile completed",
        extra={"student_id": student_id, "source": source, "found": True},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_student_profile(profile))],
        structured_content=profile.model_dump(mode="json"),
    )


@mcp.tool()
async def search_students(
    name_like: str = "",
    college_id: str = "",
    course: str = "",
    status: str = "Active",
    limit: int = 20,
    source: str = "college_main",
) -> ToolResult:
    """Search for students using name, college, course, and status filters (async)."""
    name_like = name_like.strip()
    college_id = college_id.strip()
    course = course.strip()
    status = status.strip()
    source = source.strip()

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

    try:
        conn = await get_async_connection(source)
        try:
            rows = await conn.execute_fetchall(q, params)
        finally:
            await conn.close()
    except Exception as e:
        logger.exception("search_students failed", extra={"source": source})
        return _error_result(f"**Could not search students:** {e}")

    students = [StudentSummary.model_validate(dict(r)) for r in rows]
    result = StudentList(count=len(students), students=students)
    logger.info(
        "search_students completed",
        extra={"source": source, "result_count": len(students)},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_student_list(result))],
        structured_content=result.model_dump(mode="json"),
    )


@mcp.tool()
async def fee_defaulters(
    min_outstanding: int = 200, limit: int = 20, source: str = "college_main"
) -> ToolResult:
    """List students whose outstanding fees meet a minimum threshold (async)."""
    source = source.strip()
    logger.debug(
        "fee_defaulters called",
        extra={"source": source, "min_outstanding": min_outstanding, "limit": limit},
    )
    try:
        conn = await get_async_connection(source)
        try:
            rows = await conn.execute_fetchall(
                """
                SELECT f.student_id, f.student_name, f.college_name, f.course_enrolled,
                       f.outstanding_pending_fee, f.payment_status, f.last_payment_date
                FROM student_fees f
                WHERE f.outstanding_pending_fee >= ?
                  AND f.payment_status IN ('Partial','Pending')
                ORDER BY f.outstanding_pending_fee DESC LIMIT ?
                """,
                (min_outstanding, limit),
            )
        finally:
            await conn.close()
    except Exception as e:
        logger.exception("fee_defaulters failed", extra={"source": source})
        return _error_result(f"**Could not query fee defaulters:** {e}")

    defaulters = [FeeDefaulterResponse.model_validate(dict(r)) for r in rows]
    result = FeeDefaulterList(
        count=len(defaulters),
        min_outstanding=float(min_outstanding),
        defaulters=defaulters,
    )
    logger.info(
        "fee_defaulters completed",
        extra={"source": source, "defaulter_count": len(defaulters)},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_fee_defaulters(result))],
        structured_content=result.model_dump(mode="json"),
    )


@mcp.tool()
async def college_summary(college_id: str, source: str = "college_main") -> ToolResult:
    """Summarize students, staff, departments, and fee totals for a college (async)."""
    college_id = college_id.strip()
    source = source.strip()
    logger.debug(
        "college_summary called", extra={"college_id": college_id, "source": source}
    )
    try:
        conn = await get_async_connection(source)
        try:
            rows = await conn.execute_fetchall(
                """
                SELECT c.college_id, c.college_name, c.college_type, c.city, c.state,
                       (SELECT COUNT(*) FROM students s
                        WHERE s.college_id = c.college_id) AS actual_students,
                       (SELECT COUNT(*) FROM faculty f
                        WHERE f.college_id = c.college_id) AS actual_faculty,
                       (SELECT COUNT(*) FROM staff st
                        WHERE st.college_id = c.college_id) AS actual_staff,
                       (SELECT COUNT(*) FROM departments d
                        WHERE d.college_id = c.college_id) AS departments,
                       (SELECT COALESCE(SUM(fee_paid),0) FROM student_fees sf
                        WHERE sf.college_id = c.college_id) AS total_fee_collected,
                       (SELECT COALESCE(SUM(outstanding_pending_fee),0) FROM student_fees sf
                        WHERE sf.college_id = c.college_id) AS total_outstanding
                FROM colleges c WHERE c.college_id = ?
                """,
                (college_id,),
            )
        finally:
            await conn.close()
    except Exception as e:
        logger.exception(
            "college_summary failed",
            extra={"college_id": college_id, "source": source},
        )
        return _error_result(f"**Could not query college:** {e}")

    if not rows:
        logger.info(
            "college_summary not found",
            extra={"college_id": college_id, "source": source},
        )
        return _error_result(f"**College not found:** `{college_id}`")

    summary = CollegeSummaryResponse.model_validate(dict(row))
    logger.info(
        "college_summary completed",
        extra={"college_id": college_id, "source": source, "found": True},
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_college_summary(summary))],
        structured_content=summary.model_dump(mode="json"),
    )


@mcp.tool()
async def list_sources() -> ToolResult:
    """List every configured data source and its access properties (async)."""
    logger.debug("list_sources called")
    sources = [
        SourceInfo(
            id=s.id,
            description=s.description,
            db_type=s.db_type,
            read_only=s.read_only,
        )
        for s in SOURCES.values()
    ]
    result = SourcesList(count=len(sources), sources=sources)
    logger.info("list_sources completed", extra={"source_count": len(sources)})
    return ToolResult(
        content=[TextContent(type="text", text=render_sources_list(result))],
        structured_content=result.model_dump(mode="json"),
    )


# ════════════════════════════════════════════════════════════════
# Resources  (unchanged — still return markdown strings)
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


@mcp.resource("schema://college_db")
async def college_db_schema() -> str:
    """Full schema of the default college database, as Markdown."""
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


@mcp.resource("stats://college_db")
async def college_db_stats() -> str:
    """Row counts for every table — quick sanity check."""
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
- All tools return markdown in `content` and JSON in `structured_content`.
"""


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
# Prompts  (unchanged)
# ════════════════════════════════════════════════════════════════


@mcp.prompt()
def find_colleges(city: str = "", college_type: str = "") -> str:
    """Reusable prompt: guide a user to colleges matching a filter."""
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
   - 1–2 sentence interpretation

   ### Fees
   - total course fee, scholarship, paid, outstanding, payment status
   - is outstanding > 0 and status in (Partial, Pending)? Flag as “at risk”.

   ### Recommendation
   - one actionable next step

Never fabricate values; every number must come from a tool call.
"""


@mcp.prompt()
def audit_fee_defaulters(min_outstanding: int = 20000, limit: int = 20) -> str:
    """Reusable prompt: structured fee-defaulters audit."""
    return f"""Produce a fee-defaulters audit from the `college-info` server.

1. Call `fee_defaulters` with `min_outstanding={min_outstanding}`, `limit={limit}`.
2. For each returned student, call `college_summary` for their college to
   get the college-level context.
3. Present:

   ### Top defaulters (outstanding ≥ ₹{min_outstanding:,})
   A Markdown table sorted by outstanding descending.

   ### Concentration by college
   A second table: college → count → sum of outstanding.

   ### Observations
   3–5 bullet points.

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
3. Present a single Markdown table comparing: name, city/state, students,
   faculty, staff, departments, total fees collected, total outstanding.
4. Add a short *Verdict* (2–3 sentences).

If either college is not found, name the missing one and stop.
"""


# ════════════════════════════════════════════════════════════════
# Server Entry Point
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logger.info("Starting Indian College Directory MCP server")
    mcp.run()
