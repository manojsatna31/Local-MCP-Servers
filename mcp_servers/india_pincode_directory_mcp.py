"""MCP server for searching and exploring the India Pincode Directory.

The CSV is loaded once into an in-memory DuckDB table at startup.  Search,
resource, and prompt handlers then use that shared connection for fast,
read-only access without repeatedly parsing the source file.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import duckdb
from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp.types import TextContent

# Project-root discovery must run before importing any project-local modules.
_SCRIPT = Path(__file__).resolve()
_PROJECT_ROOT = _SCRIPT.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from dotenv import load_dotenv

from logging_setup import get_logger
from model.pincode_model import PincodeRecord

load_dotenv(_PROJECT_ROOT / ".env")

logger = get_logger("indian_pincode_mcp")
mcp = FastMCP("Indian PinCode Directory Server")

# Validate the source before creating the database so startup fails clearly
# when the expected dataset is missing or has been moved.
CSV_PATH = _PROJECT_ROOT / "data/india_pincode_directory_DEC_2026.csv"
if not CSV_PATH.exists():
    raise FileNotFoundError(f"Pincode CSV not found: {CSV_PATH}")


# Load the CSV once at startup for millisecond query speeds.  Reading every
# column as VARCHAR preserves leading zeroes in pincodes and avoids treating
# source values such as "NA" as numeric nulls or special strings.
con = duckdb.connect(":memory:")
con.execute(f"""
    CREATE TABLE directory AS
    SELECT * FROM read_csv_auto('{CSV_PATH}', all_varchar=True)
""")


def render_pincode_summary(records: list[PincodeRecord]) -> str:
    """Render pincode search results as a human-readable summary.

    Args:
        records: Pincode records to summarize.

    Returns:
        A textual summary, or a clear no-results message.
    """
    if not records:
        return "No matching post offices found."

    # Grouping by PIN code keeps multiple post offices for the same code
    # together and lets callers identify the primary code in sorted order.
    by_pincode: dict[str, list[PincodeRecord]] = defaultdict(list)
    for r in records:
        by_pincode[r.pincode].append(r)

    district = records[0].district
    state = records[0].statename

    lines: list[str] = [
        (
            f"Found {len(records)} post office(s) across "
            f"{len(by_pincode)} pincode(s) in {district}, {state}:"
        ),
        "",
    ]

    pincodes_sorted = sorted(by_pincode)

    # First pincode in sort order is the primary (lowest number, matches city HQ)
    primary_pc = pincodes_sorted[0]
    primary_recs = by_pincode[primary_pc]
    primary_offices = ", ".join(r.officename for r in primary_recs[:4])
    if len(primary_recs) > 4:
        primary_offices += f", +{len(primary_recs) - 4} more"

    lines.append(f"Primary: {primary_pc} — {primary_offices}")
    lines.append("")

    if len(pincodes_sorted) > 1:
        lines.append("Other pincodes in the same district:")
        for pc in pincodes_sorted[1:]:
            recs = by_pincode[pc]
            offices = ", ".join(r.officename for r in recs[:3])
            if len(recs) > 3:
                offices += f", +{len(recs) - 3} more"
            lines.append(f"  {pc} — {offices}")

    return "\n".join(lines)


def render_pincode_table(records: list[PincodeRecord]) -> str:
    """Render pincode search results as a compact Markdown table.

    Args:
        records: Pincode records to format.

    Returns:
        A Markdown table, or a clear no-results message.
    """
    if not records:
        return "No matching post offices found."

    by_pincode: dict[str, list[PincodeRecord]] = defaultdict(list)
    for r in records:
        by_pincode[r.pincode].append(r)

    pincodes_sorted = sorted(by_pincode)
    district = records[0].district
    state = records[0].statename

    lines = [
        (
            f"Found {len(records)} post office(s) across "
            f"{len(by_pincode)} pincode(s) in {district}, {state}:"
        ),
        "",
        "| Pincode | Post Offices | Type | Delivery |",
        "|---|---|---|---|",
    ]

    for i, pc in enumerate(pincodes_sorted):
        recs = by_pincode[pc]
        offices = ", ".join(r.officename for r in recs[:3])
        if len(recs) > 3:
            offices += f", +{len(recs) - 3} more"
        office_types = ", ".join(sorted({r.officetype for r in recs}))
        delivery_types = ", ".join(sorted({r.delivery for r in recs}))
        marker = " **(primary)**" if i == 0 else ""
        lines.append(
            f"| {pc}{marker} | {offices} | {office_types} | {delivery_types} |"
        )

    return "\n".join(lines)


@mcp.tool()
def search_pincode_directory(query: str, limit: int = 10) -> ToolResult:
    """Search the India Pincode Directory by pincode, post office name,
    district, division, region, circle, or state.

    Results are ranked: exact district match first, then exact office name,
    then substring matches; ties broken by ascending pincode.

    Args:
        query: Search term (e.g. '504273', 'Thane', 'Adilabad', 'Telangana').
        limit: Maximum rows to return (default 10, max 25).

    Returns:
        A Markdown table plus structured records matching the search.

    Raises:
        duckdb.Error: If the in-memory database query cannot be executed.
    """
    # Clamp user input so the MCP endpoint remains predictable even when
    # callers pass a negative or excessively large limit.
    safe_limit = min(max(1, limit), 25)
    search_pattern = f"%{query.strip()}%"

    # Relevance is calculated in SQL before the result limit is applied.
    # Parameterized predicates also prevent search text from being interpreted
    # as SQL and keep PIN codes, which are strings, from losing leading zeroes.
    sql = """
        SELECT *,
          CASE
            WHEN UPPER(district)    = UPPER(?) THEN 0
            WHEN UPPER(officename)  = UPPER(?) THEN 1
            WHEN UPPER(district)    LIKE UPPER(?) THEN 2
            WHEN UPPER(officename)  LIKE UPPER(?) THEN 3
            WHEN UPPER(statename)   LIKE UPPER(?) THEN 4
            WHEN UPPER(divisionname) LIKE UPPER(?) THEN 5
            WHEN UPPER(regionname)  LIKE UPPER(?) THEN 6
            WHEN UPPER(circlename)  LIKE UPPER(?) THEN 7
            ELSE 8
          END AS _relevance
        FROM directory
        WHERE pincode ILIKE ?
           OR officename ILIKE ?
           OR district ILIKE ?
           OR statename ILIKE ?
           OR divisionname ILIKE ?
           OR regionname ILIKE ?
           OR circlename ILIKE ?
        ORDER BY _relevance, pincode
        LIMIT ?
    """
    params = [query, query] + [search_pattern] * 13 + [safe_limit]

    cursor = con.execute(sql, params)
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()

    # Convert each database row to the shared PincodeRecord model while
    # omitting the internal relevance column used only for ordering.
    records = [
        PincodeRecord(
            **{k: v for k, v in dict(zip(columns, row)).items() if k != "_relevance"}
        )
        for row in rows
    ]

    # The table format is currently chosen because it is compact and remains
    # readable in MCP text responses; the summary renderer remains reusable.
    prose = render_pincode_table(records)

    logger.info(
        "search_pincode_directory completed",
        extra={"query": query, "limit": limit},
    )

    return ToolResult(
        content=[TextContent(type="text", text=prose)],
        structured_content={
            "query": query,
            "count": len(records),
            "records": [r.model_dump() for r in records],
        },
    )


# ---------------------------------------------------------------------------
# MCP resources: read-only views over the directory data
# ---------------------------------------------------------------------------


@mcp.resource("pincode://stats")
def pincode_stats() -> str:
    """Get total records, distinct PIN codes, states, and column names.

    Returns:
        Directory coverage statistics serialized as JSON.
    """
    total_row = con.execute("SELECT COUNT(*) FROM directory").fetchone()
    total = total_row[0] if total_row is not None else 0
    cols = [
        desc[0] for desc in con.execute("SELECT * FROM directory LIMIT 0").description
    ]
    distinct_pincodes_row = con.execute(
        "SELECT COUNT(DISTINCT pincode) FROM directory"
    ).fetchone()
    distinct_pincodes = (
        distinct_pincodes_row[0] if distinct_pincodes_row is not None else 0
    )
    states_row = con.execute(
        "SELECT COUNT(DISTINCT statename) FROM directory"
    ).fetchone()
    states = states_row[0] if states_row is not None else 0
    return json.dumps(
        {
            "total_records": total,
            "distinct_pincodes": distinct_pincodes,
            "states": states,
            "columns": cols,
        },
        indent=2,
    )


@mcp.resource("pincode://schema")
def pincode_schema() -> str:
    """Get the column reference and search guidance for the directory.

    Returns:
        Schema descriptions serialized as JSON.
    """
    return json.dumps(
        {
            "columns": {
                "circlename": "Postal circle (e.g. 'Telangana Circle')",
                "regionname": "Postal region (e.g. 'Hyderabad Region')",
                "divisionname": "Postal division (e.g. 'Adilabad Division')",
                "officename": "Post office name (e.g. 'Kothimir B.O')",
                "pincode": "6-digit PIN code (leading zeros preserved as text)",
                "officetype": "BO = Branch Office, PO = Sub/Head Office",
                "delivery": "'Delivery' or 'Non-Delivery'",
                "district": "District name (upper-cased in source data)",
                "statename": "State name (upper-cased in source data)",
                "latitude": "Decimal latitude (text, may be empty)",
                "longitude": "Decimal longitude (text, may be empty)",
            },
            "search_hint": "Call search_pincode_directory with any of these values as `query`.",
        },
        indent=2,
    )


@mcp.resource("pincode://sample")
def pincode_sample() -> str:
    """Get five sample records from the directory.

    Returns:
        The first five directory rows serialized as a JSON array.
    """
    rows = con.execute("SELECT * FROM directory LIMIT 5").fetchall()
    cols = [
        desc[0] for desc in con.execute("SELECT * FROM directory LIMIT 0").description
    ]
    return json.dumps([dict(zip(cols, r)) for r in rows], indent=2)


@mcp.resource("pincode://states")
def pincode_states() -> str:
    """Get every state with its corresponding record count.

    Returns:
        State names and counts, ordered by count descending, as JSON.
    """
    rows = con.execute(
        "SELECT statename, COUNT(*) AS records FROM directory "
        "GROUP BY statename ORDER BY records DESC"
    ).fetchall()
    return json.dumps(
        [{"state": r[0], "records": r[1]} for r in rows],
        indent=2,
    )


@mcp.resource("pincode://state/{statename}")
def pincode_by_state(statename: str) -> str:
    """Get district-level record and PIN-code counts for a state.

    Args:
        statename: State name to match case-insensitively.

    Returns:
        District coverage for the state as JSON, or an error object if absent.
    """
    rows = con.execute(
        "SELECT district, COUNT(*) AS records, COUNT(DISTINCT pincode) AS pincodes "
        "FROM directory WHERE UPPER(statename) = UPPER(?) "
        "GROUP BY district ORDER BY records DESC",
        [statename],
    ).fetchall()
    if not rows:
        return json.dumps({"error": f"No records found for state '{statename}'."})
    total = sum(r[1] for r in rows)
    return json.dumps(
        {
            "state": statename,
            "total_records": total,
            "districts": [
                {"district": r[0], "records": r[1], "pincodes": r[2]} for r in rows
            ],
        },
        indent=2,
    )


@mcp.resource("pincode://pincode/{code}")
def pincode_by_code(code: str) -> str:
    """Get all post offices registered under a 6-digit PIN code.

    Args:
        code: PIN code to look up; surrounding whitespace is ignored.

    Returns:
        Matching post-office records as JSON, or an error object if absent.
    """
    rows = con.execute(
        "SELECT * FROM directory WHERE pincode = ?", [code.strip()]
    ).fetchall()
    cols = [
        desc[0] for desc in con.execute("SELECT * FROM directory LIMIT 0").description
    ]
    if not rows:
        return json.dumps({"error": f"No records found for pincode '{code}'."})
    return json.dumps(
        {
            "pincode": code,
            "count": len(rows),
            "records": [dict(zip(cols, r)) for r in rows],
        },
        indent=2,
    )


# ---------------------------------------------------------------------------
# MCP prompts: reusable, structured instructions for directory workflows
# ---------------------------------------------------------------------------


@mcp.prompt()
def lookup_pincode_prompt(pincode: str) -> str:
    """Look up a specific PIN code and summarise the result.

    Args:
        pincode: The 6-digit PIN code to look up.

    Returns:
        Step-by-step instructions for resolving and reporting a PIN code.
    """
    return (
        f"Look up PIN code {pincode} using the India Pincode Directory.\n\n"
        "Steps:\n"
        f"1. Read resource pincode://pincode/{pincode} for the raw records "
        f"(or call search_pincode_directory with query='{pincode}', limit=25).\n"
        "2. Report state, district, division, region, circle, and number of post offices.\n"
        "3. List each post office with its type (BO/PO) and delivery status.\n"
        "4. If the user asked for a specific service (e.g. Delivery only), filter accordingly."
    )


@mcp.prompt()
def find_post_offices_prompt(district: str, state: str = "") -> str:
    """Find all post offices in a district (optionally filtered by state).

    Args:
        district: District name.
        state: Optional state name to disambiguate.

    Returns:
        Step-by-step instructions for finding and grouping district offices.
    """
    extra = f" in state {state}" if state else ""
    return (
        f"Find post offices in {district}{extra} using search_pincode_directory.\n\n"
        "Suggested flow:\n"
        f"1. Call search_pincode_directory with query='{district}', limit=25.\n"
        "2. Group results by delivery type (Delivery / Non-Delivery).\n"
        "3. List pincodes covered and the post-office count for each.\n"
        "4. If the user gave a specific pincode inside the district, narrow further."
    )


@mcp.prompt()
def state_overview_prompt(state: str) -> str:
    """Provide an overview of one state's postal network.

    Args:
        state: State name (e.g. 'TELANGANA').

    Returns:
        Instructions for summarizing the state's districts and postal records.
    """
    return (
        f"Summarise the postal network for {state}.\n\n"
        "Steps:\n"
        f"1. Read resource pincode://state/{state} for the district breakdown.\n"
        "2. Report total records, number of districts, top 3 districts by record count.\n"
        "3. Mention the state's postal circle and region if visible in a sample record.\n"
        "4. If the user wants coordinates, list the lat/long of the top 3 districts' pincodes."
    )


@mcp.prompt()
def pincode_validation_prompt(codes: str) -> str:
    """Validate one or more PIN codes against the directory.

    Args:
        codes: Comma-separated list of 6-digit PIN codes.

    Returns:
        Instructions for validating codes and returning a compact status table.
    """
    return (
        "Validate the following PIN codes against the India Pincode Directory:\n"
        f"{codes}\n\n"
        "For each code:\n"
        "1. Call search_pincode_directory with query=<code>, limit=25.\n"
        "2. If records are found, report state + district + post-office count.\n"
        "3. If no records, mark the code as 'not found'.\n"
        "Return a compact table: code | status | state | district | #offices."
    )


@mcp.prompt()
def nearby_analysis_prompt(pincode: str, radius_note: str = "50 km") -> str:
    """Analyse post offices near a pincode using lat/long from the records.

    Args:
        pincode: The 6-digit PIN code to anchor the analysis.
        radius_note: Free-form note about the desired radius.

    Returns:
        Instructions for a coordinate-safe nearby-post-office analysis.
    """
    return (
        f"Analyse post offices near PIN code {pincode} "
        f"(approximate radius: {radius_note}).\n\n"
        "Steps:\n"
        f"1. Read resource pincode://pincode/{pincode} to get anchor lat/long.\n"
        f"2. Call search_pincode_directory with query='{pincode}' to confirm the area.\n"
        "3. If the user wants nearby alternatives, search for the district name.\n"
        "4. Report distance estimates only when both anchor and candidate have lat/long.\n"
        "Do not invent coordinates."
    )


if __name__ == "__main__":
    logger.info("Starting Indian PinCode Directory MCP server")
    mcp.run()
