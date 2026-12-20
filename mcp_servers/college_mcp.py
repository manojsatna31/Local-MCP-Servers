"""
College Info MCP Server
Read-only MCP server over college_university.db (loader schema)
"""
import os
import sqlite3
from pathlib import Path
import re

from dataclasses import dataclass


from fastmcp import FastMCP

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv(
    "COLLEGE_DB_PATH",
    BASE.parent / "college_db" / "college_university.db"
))

mcp = FastMCP("College Info Server")

FORBIDDEN = ("insert", "update", "delete", "drop", "alter", "create", "replace", "attach", "detach")
MAX_ROWS = 200
_FORBIDDEN_RE = re.compile(
    r"\b(" + "|".join(FORBIDDEN) + r")\b",
    re.IGNORECASE,
)

@dataclass
class DataSource:
    id: str                    # "college_main", "fees_archive"
    description: str           # "Primary college database"
    db_type: str               # "sqlite" | "postgres" | "mysql"
    connection: str            # path or DSN
    read_only: bool = True
    schemas: list[str] | None = None   # whitelist tables, optional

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



def _validate_select(sql: str) -> str:
    """Validate and normalize a SQL statement before it is executed.

    Args:
        sql: SQL text submitted by the MCP client.

    Returns:
        The trimmed SQL statement.

    Raises:
        ValueError: If the statement is not a SELECT or contains a forbidden
            write or database-management keyword.
    """
    low = sql.strip().lower()
    if not low.startswith("select"):
        raise ValueError("Only SELECT statements are allowed.")
    if _FORBIDDEN_RE.search(sql):
        raise ValueError(f"Forbidden keyword found in SQL: {sql}")
    return sql.strip()



def get_connection(source_id: str = "college_main"):
    """Open a read-only database connection for a configured data source.

    Args:
        source_id: Identifier from ``SOURCES``. Defaults to ``college_main``.

    Returns:
        A SQLite connection configured with row access by column name.

    Raises:
        KeyError: If ``source_id`` is not configured.
        NotImplementedError: For a configured database type that does not have
            a connection implementation yet.
    """
    src = SOURCES[source_id]
    if src.db_type == "sqlite":
        conn = sqlite3.connect(src.connection)
        conn.row_factory = sqlite3.Row
        if src.read_only:
            conn.execute("PRAGMA query_only = ON")
        return conn
    elif src.db_type == "postgres":
        # later: psycopg connection
        raise NotImplementedError("PostgreSQL source not implemented yet")
    else:
        raise NotImplementedError(f"Unsupported database type: {src.db_type}")

# ---------- Generic tools ----------
@mcp.tool()
def list_tables(source: str = "college_main") -> list[str]:
    """List the available tables in a configured college database.

    Args:
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        Table names sorted alphabetically.
    """
    conn = get_connection(source)
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [r["name"] for r in rows]
    finally:
        conn.close()


@mcp.tool()
def describe_table(table_name: str, source: str = "college_main") -> dict:
    """Describe the columns and constraints of a database table.

    Args:
        table_name: Name of an existing table.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        A dictionary containing the table name and column metadata, including
        name, type, nullability, default value, and primary-key position.

    Raises:
        ValueError: If ``table_name`` is not present in the database.
    """
    conn = get_connection(source)
    if table_name not in tables:
        raise ValueError(f"Unknown table: {table_name}. Available: {tables}")
    try:
         tables = [r["name"] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()]
         if table_name not in tables:
             raise ValueError(f"Unknown table: {table_name}")
         cols = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
         return {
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
    finally:
        conn.close()


@mcp.tool()
def read_query(sql: str, limit: int = 50, source: str = "college_main") -> dict:
    """Execute a read-only SELECT query and return a bounded result set.

    Args:
        sql: SQL SELECT statement to execute. Write statements and restricted
            database-management keywords are rejected.
        limit: Maximum number of rows to return. The value is limited to 1-200.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        A dictionary containing the returned row count, a truncation flag, and
        the result rows.
    """
    sql = _validate_select(sql)
    limit = min(max(1, limit), MAX_ROWS)
    conn = get_connection(source)
    try:
        rows = conn.execute(sql).fetchmany(limit + 1)
        truncated = len(rows) > limit
        rows = rows[:limit]
        return {
            "row_count": len(rows),
            "truncated": truncated,
            "rows": [dict(r) for r in rows],
        }
    finally:
        conn.close()


# ---------- Domain tools (built on your real schema) ----------
@mcp.tool()
def list_colleges(city: str = "", college_type: str = "", limit: int = 20, source: str = "college_main") -> list[dict]:
    """List colleges, with optional city and college-type filters.

    Args:
        city: Partial city name to match using a case-insensitive-style text
            search. An empty value does not filter by city.
        college_type: Partial college-type name to match. An empty value does
            not filter by type.
        limit: Maximum number of colleges to return.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        Colleges ordered by registered student count, highest first.
    """
    q = """SELECT college_id, college_name, city, state, college_type,
                  university_affiliation, total_students_registered,
                  total_faculty_members
           FROM colleges WHERE 1=1"""
    params = []
    if city:
        q += " AND city LIKE ?"; params.append(f"%{city}%")
    if college_type:
        q += " AND college_type LIKE ?"; params.append(f"%{college_type}%")
    q += " ORDER BY total_students_registered DESC LIMIT ?"; params.append(limit)
    conn = get_connection(source)
    try:
        return [dict(r) for r in conn.execute(q, params).fetchall()]
    finally:
        conn.close()


@mcp.tool()
def student_profile(student_id: str, source: str = "college_main") -> dict:
    """Return a student's profile, fee summary, and academic counts.

    Args:
        student_id: Unique student identifier.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        A student record containing college and course details, fee status,
        failed-subject count, average university percentage, and
        ineligible-subject count. Returns an error dictionary if not found.
    """
    conn = get_connection(source)
    try:
        row = conn.execute("""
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
        """, (student_id,)).fetchone()
        return dict(row) if row else {"error": f"Student not found: {student_id}"}
    finally:
        conn.close()


@mcp.tool()
def search_students(name_like: str = "", college_id: str = "",
                    course: str = "", status: str = "Active", limit: int = 20,
                    source: str = "college_main") -> list[dict]:
    """Search for students using name, college, course, and status filters.

    Args:
        name_like: Partial student name to match. An empty value skips this
            filter.
        college_id: Exact college identifier. An empty value skips this filter.
        course: Partial course name to match. An empty value skips this filter.
        status: Exact student-status value. Defaults to ``Active``.
        limit: Maximum number of matching students to return.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        Matching student records ordered by the database result order.
    """
    q = """SELECT student_id, student_name, college_name, course_enrolled,
                  current_semester, roll_number, student_status
           FROM students WHERE student_status = ?"""
    params = [status]
    if name_like:
        q += " AND student_name LIKE ?"; params.append(f"%{name_like}%")
    if college_id:
        q += " AND college_id = ?"; params.append(college_id)
    if course:
        q += " AND course_enrolled LIKE ?"; params.append(f"%{course}%")
    if status:
        q += " AND student_status = ?"; params.append(status)

    q += " LIMIT ?"; params.append(limit)
    conn = get_connection(source)
    try:
        return [dict(r) for r in conn.execute(q, params).fetchall()]
    finally:
        conn.close()


@mcp.tool()
def fee_defaulters(min_outstanding: int = 20000, limit: int = 20,
                   source: str = "college_main") -> list[dict]:
    """List students whose outstanding fees meet a minimum threshold.

    Args:
        min_outstanding: Minimum outstanding-fee amount, inclusive.
            Defaults to 20,000.
        limit: Maximum number of defaulters to return.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        Students with pending or partial payments, ordered by outstanding fee
        amount from highest to lowest.
    """
    conn = get_connection(source)
    try:
        rows = conn.execute("""
            SELECT f.student_id, f.student_name, f.college_name, f.course_enrolled,
                   f.total_course_fee, f.scholarship_amount, f.fee_paid,
                   f.outstanding_pending_fee, f.payment_status, f.last_payment_date
            FROM student_fees f
            WHERE f.outstanding_pending_fee >= ?
              AND f.payment_status IN ('Partial','Pending')
            ORDER BY f.outstanding_pending_fee DESC LIMIT ?
        """, (min_outstanding, limit)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@mcp.tool()
def college_summary(college_id: str, source: str = "college_main") -> dict:
    """Summarize students, staff, departments, and fee totals for a college.

    Args:
        college_id: Unique college identifier.
        source: Data-source identifier. Defaults to ``college_main``.

    Returns:
        College identity and aggregate counts for students, faculty, staff,
        departments, collected fees, and outstanding fees. Returns an error
        dictionary if the college is not found.
    """
    conn = get_connection(source)
    try:
        row = conn.execute("""
            SELECT c.college_id, c.college_name, c.college_type, c.city, c.state,
                   (SELECT COUNT(*) FROM students s WHERE s.college_id = c.college_id) AS actual_students,
                   (SELECT COUNT(*) FROM faculty f WHERE f.college_id = c.college_id) AS actual_faculty,
                   (SELECT COUNT(*) FROM staff st WHERE st.college_id = c.college_id) AS actual_staff,
                   (SELECT COUNT(*) FROM departments d WHERE d.college_id = c.college_id) AS departments,
                   (SELECT COALESCE(SUM(fee_paid),0) FROM student_fees sf WHERE sf.college_id = c.college_id) AS total_fee_collected,
                   (SELECT COALESCE(SUM(outstanding_pending_fee),0) FROM student_fees sf WHERE sf.college_id = c.college_id) AS total_outstanding
            FROM colleges c WHERE c.college_id = ?
        """, (college_id,)).fetchone()
        return dict(row) if row else {"error": f"College not found: {college_id}"}
    finally:
        conn.close()

@mcp.tool()
def list_sources() -> list[dict]:
    """List every configured data source and its access properties.

    Returns:
        A list containing each source's identifier, description, database type,
        and read-only status.
    """
    return [
        {"id": s.id, "description": s.description, "db_type": s.db_type, "read_only": s.read_only}
        for s in SOURCES.values()
    ]

@mcp.resource("datasources://overview")
def sources_overview() -> str:
    """Format an overview of configured data sources for MCP clients.

    Returns:
        A human-readable text block containing each source's identifier,
        description, database type, and read-only status.
    """
    lines = ["CONFIGURED DATA SOURCES:"]
    for s in SOURCES.values():
        lines.append(f"- {s.id}: {s.description} ({s.db_type}, read_only={s.read_only})")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()