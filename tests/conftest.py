"""Shared pytest fixtures for the MCP server test suite.

All tests are OFFLINE:
- Stock server tests mock yfinance completely (no network).
- College server tests use a temporary SQLite file created on the fly.
- Integration tests spawn the real servers but do not hit the network.
"""

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

# ── Ensure the repo root is importable ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ── Deterministic env BEFORE any server module imports ──
# Server modules may call load_dotenv(); with default override=False,
# pre-set env vars win. So setting them here means tests get predictable
# config regardless of whatever is in the developer's .env.
os.environ.setdefault(
    "INDEX_TICKERS",
    '{"NIFTY50":"^NSEI","NIFTY_50":"^NSEI","NIFTY":"^NSEI"}',
)
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault("LOG_FILE", "")  # disables file logging in tests


# ════════════════════════════════════════════════════════════════
# College DB fixture (session-scoped temporary SQLite)
# ════════════════════════════════════════════════════════════════

_SCHEMA_SQL = """
CREATE TABLE colleges (
    college_id TEXT PRIMARY KEY,
    college_name TEXT NOT NULL,
    city TEXT,
    state TEXT,
    college_type TEXT,
    university_affiliation TEXT,
    total_students_registered INTEGER DEFAULT 0,
    total_faculty_members INTEGER DEFAULT 0
);
CREATE TABLE students (
    student_id TEXT PRIMARY KEY,
    student_name TEXT NOT NULL,
    college_id TEXT,
    college_name TEXT,
    course_enrolled TEXT,
    current_semester INTEGER,
    student_status TEXT,
    contact_number TEXT,
    email_address TEXT,
    roll_number TEXT
);
CREATE TABLE student_fees (
    student_id TEXT,
    student_name TEXT,
    college_id TEXT,
    college_name TEXT,
    course_enrolled TEXT,
    total_course_fee REAL,
    scholarship_amount REAL,
    fee_paid REAL,
    outstanding_pending_fee REAL,
    payment_status TEXT,
    last_payment_date TEXT
);
CREATE TABLE university_results (
    student_id TEXT,
    pass_fail_status TEXT,
    percentage REAL
);
CREATE TABLE college_exams (
    student_id TEXT,
    eligibility_status TEXT
);
CREATE TABLE faculty (
    faculty_id TEXT,
    college_id TEXT
);
CREATE TABLE staff (
    staff_id TEXT,
    college_id TEXT
);
CREATE TABLE departments (
    department_id TEXT,
    college_id TEXT
);
"""

_SEED_SQL = """
INSERT INTO colleges VALUES
    ('C001', 'Test Engineering College', 'Mumbai', 'Maharashtra',
     'Engineering', 'University of Mumbai', 100, 20),
    ('C002', 'Test Arts College', 'Pune', 'Maharashtra',
     'Arts', 'Pune University', 50, 10);

INSERT INTO students VALUES
    ('STU001', 'Alice Sharma', 'C001', 'Test Engineering College',
     'Computer Science', 4, 'Active', '9999999991',
     'alice@test.edu', 'R001'),
    ('STU002', 'Bob Patel', 'C001', 'Test Engineering College',
     'Mechanical', 2, 'Active', '9999999992',
     'bob@test.edu', 'R002'),
    ('STU003', 'Carol Singh', 'C002', 'Test Arts College',
     'History', 6, 'Inactive', '9999999993',
     'carol@test.edu', 'R003');

INSERT INTO student_fees VALUES
    ('STU001', 'Alice Sharma', 'C001', 'Test Engineering College',
     'Computer Science', 100000, 10000, 90000, 0, 'Paid', '2024-01-15'),
    ('STU002', 'Bob Patel', 'C001', 'Test Engineering College',
     'Mechanical', 100000, 0, 50000, 50000, 'Partial', '2024-01-20'),
    ('STU003', 'Carol Singh', 'C002', 'Test Arts College',
     'History', 30000, 0, 0, 30000, 'Pending', '2024-01-10');

INSERT INTO university_results VALUES
    ('STU001', 'Pass', 85.5),
    ('STU001', 'Pass', 78.0),
    ('STU002', 'Fail', 40.0);

INSERT INTO college_exams VALUES
    ('STU002', 'Not Eligible');

INSERT INTO faculty VALUES ('F001', 'C001'), ('F002', 'C001');
INSERT INTO staff VALUES ('S001', 'C001');
INSERT INTO departments VALUES ('D001', 'C001'), ('D002', 'C001');
"""


@pytest.fixture(scope="session")
def college_db_path():
    """Session-scoped temp SQLite DB with the minimal schema + seed."""
    fd, path = tempfile.mkstemp(suffix=".db", prefix="college_test_")
    os.close(fd)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(_SCHEMA_SQL)
        conn.executescript(_SEED_SQL)
        conn.commit()
    finally:
        conn.close()
    yield path
    try:
        os.unlink(path)
    except OSError:
        pass


@pytest.fixture
def college_server(college_db_path, monkeypatch):
    """Import college_mcp, patch its DB path, return the module."""
    from mcp_servers import college_mcp  # noqa: WPS433 (test-time import)

    monkeypatch.setattr(
        college_mcp.SOURCES["college_main"],
        "connection",
        college_db_path,
    )
    return college_mcp


def _tool_funcs(server_module):
    """Return {tool_name: raw_async_fn} for a server module.

    FastMCP 2.x's ``@mcp.tool()`` decorator registers the tool with the
    manager *and* returns the original function unchanged, so the
    decorated async functions are still callable as raw coroutines from
    the module namespace — no need to reach into the manager.

    The list below covers every tool the two servers expose. If you add
    a new tool, add its function name here too.
    """
    tool_names = [
        # stock server
        "get_stock_quote",
        "get_stock_history",
        "get_stock_news",
        "get_company_info",
        "get_index",
        "get_key_stats",
        "get_corporate_actions",
        # college server
        "list_tables",
        "describe_table",
        "read_query",
        "list_colleges",
        "student_profile",
        "search_students",
        "fee_defaulters",
        "college_summary",
        "list_sources",
        # pincode server  ← NEW
        "search_pincode_directory",
    ]
    return {
        name: getattr(server_module, name)
        for name in tool_names
        if hasattr(server_module, name)
    }


@pytest.fixture
def college_tools(college_server):
    """Dict of {tool_name: raw_async_fn} for the college server."""
    return _tool_funcs(college_server)


@pytest.fixture
def stock_server():
    """Import the stock server module."""
    from mcp_servers import indian_stock_market_mcp

    return indian_stock_market_mcp


@pytest.fixture
def stock_tools(stock_server):
    """Dict of {tool_name: raw_async_fn} for the stock server."""
    return _tool_funcs(stock_server)


# ════════════════════════════════════════════════════════════════
# Fake yfinance
# ════════════════════════════════════════════════════════════════

@pytest.fixture
def fake_yfinance(stock_server, monkeypatch):
    """Replace yfinance.Ticker with a deterministic fake for tests."""
    import pandas as pd

    class FakeTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        @property
        def info(self):
            return {
                "longName": "Test Company Ltd",
                "shortName": "TestCo",
                "sector": "Technology",
                "industry": "Software",
                "website": "https://testco.example",
                "longBusinessSummary": "A test company for unit tests.",
                "trailingPE": 25.5,
                "forwardPE": 22.0,
                "priceToBook": 5.0,
                "trailingEps": 40.0,
                "returnOnEquity": 0.20,
                "returnOnAssets": 0.10,
                "profitMargins": 0.15,
                "debtToEquity": 30.0,
                "currentRatio": 2.5,
                "dividendYield": 0.02,
                "beta": 1.1,
                "fiftyTwoWeekHigh": 3500.0,
                "fiftyTwoWeekLow": 2000.0,
                "averageVolume10days": 1000000,
                "marketCap": 1000000000000,
            }

        @property
        def fast_info(self):
            return {"marketCap": 1000000000000}

        @property
        def news(self):
            return [
                {
                    "content": {
                        "title": "Test Headline 1",
                        "provider": {"displayName": "TestSource"},
                        "canonicalUrl": {"url": "https://example.com/1"},
                    }
                },
                {
                    "content": {
                        "title": "Test Headline 2",
                        "provider": {"displayName": "TestSource"},
                        "canonicalUrl": {"url": "https://example.com/2"},
                    }
                },
            ]

        def history(self, period="1mo", interval="1d"):
            dates = pd.date_range("2024-01-01", periods=5, freq="D")
            return pd.DataFrame(
                {
                    "Open":   [100.0, 101.0, 102.0, 103.0, 104.0],
                    "High":   [102.0, 103.0, 104.0, 105.0, 106.0],
                    "Low":    [99.0,  100.0, 101.0, 102.0, 103.0],
                    "Close":  [101.0, 102.0, 103.0, 104.0, 105.0],
                    "Volume": [1_000_000, 1_100_000, 1_200_000,
                               1_300_000, 1_400_000],
                },
                index=dates,
            )

        @property
        def actions(self):
            dates = pd.date_range("2024-01-15", periods=2, freq="D")
            return pd.DataFrame(
                {
                    "Dividends":     [5.0, 3.0],
                    "Stock Splits":  [0.0, 0.0],
                    "Capital Gains": [0.0, 0.0],
                },
                index=dates,
            )

    monkeypatch.setattr(stock_server.yf, "Ticker", FakeTicker)
    return FakeTicker

# ════════════════════════════════════════════════════════════════
# Pincode server fixtures — deterministic test dataset
# ════════════════════════════════════════════════════════════════

# Small, deterministic dataset — 5 records, 3 distinct pincodes,
# 2 states (TELANGANA × 3, MAHARASHTRA × 2), 2 districts.
_PINCODE_TEST_CSV = """circlename,regionname,divisionname,officename,pincode,officetype,delivery,district,statename,latitude,longitude
Telangana Circle,Hyderabad Region,Adilabad Division,Kothimir B.O,504273,BO,Delivery,ADILABAD,TELANGANA,19.45,78.53
Telangana Circle,Hyderabad Region,Adilabad Division,Adilabad H.O,504001,HO,Delivery,ADILABAD,TELANGANA,19.68,78.53
Telangana Circle,Hyderabad Region,Adilabad Division,Adilabad B.O,504001,BO,Non-Delivery,ADILABAD,TELANGANA,19.68,78.53
Maharashtra Circle,Mumbai Region,Thane Division,Thane H.O,400601,HO,Delivery,THANE,MAHARASHTRA,19.22,72.98
Maharashtra Circle,Mumbai Region,Thane Division,Thane B.O,400601,BO,Delivery,THANE,MAHARASHTRA,19.22,72.98
"""


@pytest.fixture
def pincode_server(tmp_path, monkeypatch):
    """Provide the pincode server module with a deterministic test dataset.

    The ``india_pincode_directory_mcp`` module loads its real CSV at import
    time, so that file must exist for the module to import. This fixture:

    1. Checks the real CSV exists (skips the test if not — CI without the
       dataset will skip cleanly rather than fail at import).
    2. Writes a small deterministic CSV into ``tmp_path``.
    3. Imports the module.
    4. Replaces ``server.con`` (the DuckDB connection) with a fresh one
       loaded from the temp CSV.

    Result: resource and prompt handlers see only the 5 test records,
    regardless of what the real CSV contains.
    """
    from pathlib import Path

    real_csv = (
            Path(__file__).resolve().parent.parent
            / "data"
            / "india_pincode_directory_DEC_2026.csv"
    )
    if not real_csv.exists():
        pytest.skip(f"Pincode CSV not found at {real_csv}")

    csv_path = tmp_path / "pincode_test.csv"
    csv_path.write_text(_PINCODE_TEST_CSV, encoding="utf-8")

    from mcp_servers import india_pincode_directory_mcp as server

    import duckdb

    test_con = duckdb.connect(":memory:")
    test_con.execute(
        f"CREATE TABLE directory AS SELECT * FROM "
        f"read_csv_auto('{csv_path}', all_varchar=True)"
    )
    monkeypatch.setattr(server, "con", test_con)
    return server


@pytest.fixture
def pincode_tools(pincode_server):
    """Dict of {tool_name: raw_fn} for the pincode server."""
    return _tool_funcs(pincode_server)