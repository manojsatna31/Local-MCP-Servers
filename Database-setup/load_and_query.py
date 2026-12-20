"""
College & University Data - SQLite Loader + Query Toolkit
===========================================================
Files expected:
  csv/
    colleges.csv (1600)
    universities.csv (220)
    courses.csv
    departments.csv
    students.csv
    faculty.csv
    faculty_course_mapping.csv
    staff.csv
    university_exams.csv
    university_exam_registrations.csv
    hall_tickets.csv
    university_results.csv
    student_fees.csv
    college_exams.csv

Usage:
  # 1) Load / reload everything (creates college_university.db)
  python load_and_query.py --load

  # 2) Load + run demo complex queries
  python load_and_query.py --load --demo

  # 3) Only run queries on existing DB
  python load_and_query.py --demo

  # 4) Custom paths
  python load_and_query.py --load --db my.db --csv-dir ./csv

In Python:
  from load_and_query import load_all, get_connection
  load_all()
  conn = get_connection()
  rows = conn.execute("SELECT * FROM colleges LIMIT 5").fetchall()
"""

import argparse
import csv
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_CSV_DIR = BASE / "college_csv_data"
DEFAULT_DB = BASE.parent / "college_db" / "college_university.db"

DEFAULT_CSV_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)


# table -> (csv file, columns in order)
TABLES = {
    "colleges": ("colleges.csv", ["college_id","college_name","college_address","city","state","pincode","college_type","university_affiliation","university_id","courses_offered","total_students_registered","total_faculty_members","total_staff_members","contact_number","email_address","website"]),
    "universities": ("universities.csv", ["university_id","university_name","university_address","city","state","pincode","university_type","established_year","contact_number","email_address","website","total_affiliated_colleges","accreditation"]),
    "courses": ("courses.csv", ["course_id","course_name","department","duration_years","number_of_semesters","total_course_fee","intake_capacity","current_student_strength","status"]),
    "departments": ("departments.csv", ["department_id","department_name","college_id","college_name","hod_name","total_faculty","total_staff","email_address"]),
    "students": ("students.csv", ["student_id","student_name","date_of_birth","gender","address","city","state","pincode","contact_number","email_address","admission_date","college_id","college_name","course_enrolled","course_id","current_semester","current_year","roll_number","student_status"]),
    "faculty": ("faculty.csv", ["faculty_id","faculty_name","college_id","college_name","department","designation","qualification","specialization","joining_date","employment_type","contact_number","email_address","subjects_assigned","years_of_experience","salary","reporting_manager_hod"]),
    "faculty_course_mapping": ("faculty_course_mapping.csv", ["mapping_id","faculty_id","faculty_name","college_id","department","course_id","course_name","semester","subject_paper_name","academic_year"]),
    "staff": ("staff.csv", ["staff_id","staff_name","college_id","college_name","department","designation","joining_date","employment_type","contact_number","email_address","salary","status"]),
    "university_exams": ("university_exams.csv", ["exam_id","university_id","university_name","course_id","course_name","semester","subject_paper_name","exam_date","exam_time","exam_type","exam_center"]),
    "university_exam_registrations": ("university_exam_registrations.csv", ["registration_id","exam_id","student_id","student_name","college_id","college_name","course_name","semester","registration_date","exam_fee_status","is_reappearing_atkt_backlog"]),
    "hall_tickets": ("hall_tickets.csv", ["hall_ticket_id","registration_id","student_id","student_name","exam_id","university_name","course_name","semester","hall_ticket_number","exam_center","seat_number","issue_date","hall_ticket_status"]),
    "university_results": ("university_results.csv", ["result_id","registration_id","student_id","student_name","exam_id","university_name","course_name","semester","subject_paper_name","marks_obtained","total_marks","grade","percentage","pass_fail_status","is_reappearing","result_date"]),
    "student_fees": ("student_fees.csv", ["fee_id","student_id","student_name","college_id","college_name","course_enrolled","course_id","admission_year","current_academic_year","total_course_fee","scholarship_amount","fee_paid","outstanding_pending_fee","last_payment_date","payment_status"]),
    "college_exams": ("college_exams.csv", ["college_exam_id","student_id","student_name","roll_number","college_id","college_name","course_id","course_name","semester","subject_name","internal_marks","total_internal_marks","attendance_percentage","eligibility_status","examination_fee_status","hall_ticket_status","result_status","reappearing_subject_details"]),
}

CREATE_SQL = {
    "colleges": """CREATE TABLE IF NOT EXISTS colleges (
        college_id TEXT PRIMARY KEY, college_name TEXT, college_address TEXT,
        city TEXT, state TEXT, pincode INTEGER, college_type TEXT,
        university_affiliation TEXT, university_id TEXT,
        courses_offered TEXT, total_students_registered INTEGER,
        total_faculty_members INTEGER, total_staff_members INTEGER,
        contact_number TEXT, email_address TEXT, website TEXT
    )""",
    "universities": """CREATE TABLE IF NOT EXISTS universities (
        university_id TEXT PRIMARY KEY, university_name TEXT, university_address TEXT,
        city TEXT, state TEXT, pincode INTEGER, university_type TEXT,
        established_year INTEGER, contact_number TEXT, email_address TEXT,
        website TEXT, total_affiliated_colleges INTEGER, accreditation TEXT
    )""",
    "courses": """CREATE TABLE IF NOT EXISTS courses (
        course_id TEXT PRIMARY KEY, course_name TEXT, department TEXT,
        duration_years INTEGER, number_of_semesters INTEGER,
        total_course_fee INTEGER, intake_capacity INTEGER,
        current_student_strength INTEGER, status TEXT
    )""",
    "departments": """CREATE TABLE IF NOT EXISTS departments (
        department_id TEXT PRIMARY KEY, department_name TEXT,
        college_id TEXT, college_name TEXT, hod_name TEXT,
        total_faculty INTEGER, total_staff INTEGER, email_address TEXT,
        FOREIGN KEY(college_id) REFERENCES colleges(college_id)
    )""",
    "students": """CREATE TABLE IF NOT EXISTS students (
        student_id TEXT PRIMARY KEY, student_name TEXT, date_of_birth TEXT,
        gender TEXT, address TEXT, city TEXT, state TEXT, pincode INTEGER,
        contact_number TEXT, email_address TEXT, admission_date TEXT,
        college_id TEXT, college_name TEXT, course_enrolled TEXT, course_id TEXT,
        current_semester INTEGER, current_year INTEGER, roll_number TEXT,
        student_status TEXT,
        FOREIGN KEY(college_id) REFERENCES colleges(college_id)
    )""",
    "faculty": """CREATE TABLE IF NOT EXISTS faculty (
        faculty_id TEXT PRIMARY KEY, faculty_name TEXT, college_id TEXT,
        college_name TEXT, department TEXT, designation TEXT,
        qualification TEXT, specialization TEXT, joining_date TEXT,
        employment_type TEXT, contact_number TEXT, email_address TEXT,
        subjects_assigned TEXT, years_of_experience INTEGER, salary INTEGER,
        reporting_manager_hod TEXT,
        FOREIGN KEY(college_id) REFERENCES colleges(college_id)
    )""",
    "faculty_course_mapping": """CREATE TABLE IF NOT EXISTS faculty_course_mapping (
        mapping_id TEXT PRIMARY KEY, faculty_id TEXT, faculty_name TEXT,
        college_id TEXT, department TEXT, course_id TEXT, course_name TEXT,
        semester INTEGER, subject_paper_name TEXT, academic_year TEXT,
        FOREIGN KEY(faculty_id) REFERENCES faculty(faculty_id)
    )""",
    "staff": """CREATE TABLE IF NOT EXISTS staff (
        staff_id TEXT PRIMARY KEY, staff_name TEXT, college_id TEXT,
        college_name TEXT, department TEXT, designation TEXT,
        joining_date TEXT, employment_type TEXT, contact_number TEXT,
        email_address TEXT, salary INTEGER, status TEXT,
        FOREIGN KEY(college_id) REFERENCES colleges(college_id)
    )""",
    "university_exams": """CREATE TABLE IF NOT EXISTS university_exams (
        exam_id TEXT PRIMARY KEY, university_id TEXT, university_name TEXT,
        course_id TEXT, course_name TEXT, semester INTEGER,
        subject_paper_name TEXT, exam_date TEXT, exam_time TEXT,
        exam_type TEXT, exam_center TEXT
    )""",
    "university_exam_registrations": """CREATE TABLE IF NOT EXISTS university_exam_registrations (
        registration_id TEXT PRIMARY KEY, exam_id TEXT, student_id TEXT,
        student_name TEXT, college_id TEXT, college_name TEXT,
        course_name TEXT, semester INTEGER, registration_date TEXT,
        exam_fee_status TEXT, is_reappearing_atkt_backlog TEXT,
        FOREIGN KEY(exam_id) REFERENCES university_exams(exam_id),
        FOREIGN KEY(student_id) REFERENCES students(student_id)
    )""",
    "hall_tickets": """CREATE TABLE IF NOT EXISTS hall_tickets (
        hall_ticket_id TEXT PRIMARY KEY, registration_id TEXT, student_id TEXT,
        student_name TEXT, exam_id TEXT, university_name TEXT,
        course_name TEXT, semester INTEGER, hall_ticket_number TEXT,
        exam_center TEXT, seat_number TEXT, issue_date TEXT,
        hall_ticket_status TEXT,
        FOREIGN KEY(registration_id) REFERENCES university_exam_registrations(registration_id)
    )""",
    "university_results": """CREATE TABLE IF NOT EXISTS university_results (
        result_id TEXT PRIMARY KEY, registration_id TEXT, student_id TEXT,
        student_name TEXT, exam_id TEXT, university_name TEXT,
        course_name TEXT, semester INTEGER, subject_paper_name TEXT,
        marks_obtained INTEGER, total_marks INTEGER, grade TEXT,
        percentage REAL, pass_fail_status TEXT, is_reappearing TEXT, result_date TEXT
    )""",
    "student_fees": """CREATE TABLE IF NOT EXISTS student_fees (
        fee_id TEXT PRIMARY KEY, student_id TEXT, student_name TEXT,
        college_id TEXT, college_name TEXT, course_enrolled TEXT, course_id TEXT,
        admission_year TEXT, current_academic_year TEXT, total_course_fee INTEGER,
        scholarship_amount INTEGER, fee_paid INTEGER,
        outstanding_pending_fee INTEGER, last_payment_date TEXT, payment_status TEXT,
        FOREIGN KEY(student_id) REFERENCES students(student_id)
    )""",
    "college_exams": """CREATE TABLE IF NOT EXISTS college_exams (
        college_exam_id TEXT PRIMARY KEY, student_id TEXT, student_name TEXT,
        roll_number TEXT, college_id TEXT, college_name TEXT,
        course_id TEXT, course_name TEXT, semester INTEGER,
        subject_name TEXT, internal_marks INTEGER, total_internal_marks INTEGER,
        attendance_percentage REAL, eligibility_status TEXT,
        examination_fee_status TEXT, hall_ticket_status TEXT,
        result_status TEXT, reappearing_subject_details TEXT
    )""",
}

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_students_college ON students(college_id)",
    "CREATE INDEX IF NOT EXISTS idx_students_course ON students(course_enrolled)",
    "CREATE INDEX IF NOT EXISTS idx_students_status ON students(student_status)",
    "CREATE INDEX IF NOT EXISTS idx_faculty_college ON faculty(college_id)",
    "CREATE INDEX IF NOT EXISTS idx_faculty_dept ON faculty(department)",
    "CREATE INDEX IF NOT EXISTS idx_staff_college ON staff(college_id)",
    "CREATE INDEX IF NOT EXISTS idx_fees_student ON student_fees(student_id)",
    "CREATE INDEX IF NOT EXISTS idx_fees_outstanding ON student_fees(outstanding_pending_fee)",
    "CREATE INDEX IF NOT EXISTS idx_college_exams_student ON college_exams(student_id)",
    "CREATE INDEX IF NOT EXISTS idx_college_exams_college ON college_exams(college_id)",
    "CREATE INDEX IF NOT EXISTS idx_results_student ON university_results(student_id)",
    "CREATE INDEX IF NOT EXISTS idx_results_university ON university_results(university_name)",
    "CREATE INDEX IF NOT EXISTS idx_reg_student ON university_exam_registrations(student_id)",
    "CREATE INDEX IF NOT EXISTS idx_colleges_type ON colleges(college_type)",
    "CREATE INDEX IF NOT EXISTS idx_colleges_uni ON colleges(university_id)",
]

def get_connection(db_path=DEFAULT_DB):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def create_tables(conn):
    for tbl, sql in CREATE_SQL.items():
        conn.execute(sql)
    for idx in INDEXES:
        conn.execute(idx)
    conn.commit()

def load_csv_to_table(conn, csv_path, table, columns):
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = [[r.get(c, "") for c in columns] for r in reader]
    placeholders = ",".join(["?"]*len(columns))
    conn.execute(f"DELETE FROM {table}")
    conn.executemany(f"INSERT OR REPLACE INTO {table} ({','.join(columns)}) VALUES ({placeholders})", rows)
    conn.commit()
    return len(rows)

def load_all(db_path=DEFAULT_DB, csv_dir=DEFAULT_CSV_DIR, verbose=True):
    """Load all CSVs into SQLite. Returns dict of table -> row count."""
    csv_dir = Path(csv_dir); db_path = Path(db_path)
    conn = get_connection(db_path)
    create_tables(conn)
    counts = {}
    for table, (fname, cols) in TABLES.items():
        p = csv_dir / fname
        if not p.exists():
            print(f"SKIP {table}: missing {p}")
            continue
        n = load_csv_to_table(conn, p, table, cols)
        counts[table] = n
        if verbose:
            print(f"Loaded {table}: {n} rows from {fname}")
    conn.close()
    return counts

def table_counts(conn):
    out = {}
    for t in TABLES:
        out[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    return out

# ---------- SIMPLE RETRIEVAL ----------
def get_college(conn, college_id):
    return conn.execute("SELECT * FROM colleges WHERE college_id=?", (college_id,)).fetchone()

def get_student(conn, student_id):
    return conn.execute("SELECT * FROM students WHERE student_id=?", (student_id,)).fetchone()

def get_student_full_profile(conn, student_id):
    """Student + college + fees + college exams + university results in one call."""
    q = """
    SELECT s.*, c.college_type, c.university_affiliation, c.website AS college_website,
           f.total_course_fee, f.scholarship_amount, f.fee_paid, f.outstanding_pending_fee, f.payment_status
    FROM students s
    LEFT JOIN colleges c ON c.college_id = s.college_id
    LEFT JOIN student_fees f ON f.student_id = s.student_id
    WHERE s.student_id = ?
    """
    return conn.execute(q, (student_id,)).fetchone()

def search_students(conn, name_like="", college_id=None, course=None, status="Active", limit=20):
    q = "SELECT student_id, student_name, college_name, course_enrolled, current_semester, roll_number, student_status FROM students WHERE student_status=? "
    params = [status]
    if name_like:
        q += " AND student_name LIKE ?"; params.append(f"%{name_like}%")
    if college_id:
        q += " AND college_id=?"; params.append(college_id)
    if course:
        q += " AND course_enrolled LIKE ?"; params.append(f"%{course}%")
    q += " LIMIT ?"; params.append(limit)
    return conn.execute(q, params).fetchall()

# ---------- COMPLEX QUERIES ----------
def q_top_colleges_by_students(conn, limit=10):
    return conn.execute("""
        SELECT college_id, college_name, college_type, city, state,
               total_students_registered, total_faculty_members,
               ROUND(1.0*total_students_registered / NULLIF(total_faculty_members,0),1) AS student_faculty_ratio
        FROM colleges ORDER BY total_students_registered DESC LIMIT ?
    """, (limit,)).fetchall()

def q_college_summary_with_actual_counts(conn, limit=10):
    """Declared totals vs actual rows in students/faculty/staff - data quality check."""
    return conn.execute("""
        SELECT c.college_id, c.college_name, c.college_type,
               c.total_students_registered AS declared_students,
               (SELECT COUNT(*) FROM students s WHERE s.college_id=c.college_id) AS actual_students,
               (SELECT COUNT(*) FROM faculty f WHERE f.college_id=c.college_id) AS actual_faculty,
               (SELECT COUNT(*) FROM staff st WHERE st.college_id=c.college_id) AS actual_staff,
               ROUND(AVG(fee.outstanding_pending_fee),0) AS avg_outstanding
        FROM colleges c
        LEFT JOIN student_fees fee ON fee.college_id=c.college_id
        GROUP BY c.college_id ORDER BY actual_students DESC LIMIT ?
    """, (limit,)).fetchall()

def q_fee_defaulters(conn, min_outstanding=20000, limit=20):
    return conn.execute("""
        SELECT f.student_id, f.student_name, f.college_name, f.course_enrolled,
               f.total_course_fee, f.scholarship_amount, f.fee_paid,
               f.outstanding_pending_fee, f.payment_status, f.last_payment_date,
               s.contact_number, s.email_address
        FROM student_fees f JOIN students s ON s.student_id=f.student_id
        WHERE f.outstanding_pending_fee >= ? AND f.payment_status IN ('Partial','Pending')
        ORDER BY f.outstanding_pending_fee DESC LIMIT ?
    """, (min_outstanding, limit)).fetchall()

def q_fee_collection_by_college(conn, limit=15):
    return conn.execute("""
        SELECT college_id, college_name, COUNT(*) AS students,
               SUM(fee_paid) AS total_collected,
               SUM(outstanding_pending_fee) AS total_outstanding,
               SUM(scholarship_amount) AS total_scholarship,
               ROUND(100.0*SUM(fee_paid)/NULLIF(SUM(fee_paid+outstanding_pending_fee),0),1) AS collection_pct
        FROM student_fees GROUP BY college_id, college_name
        ORDER BY total_outstanding DESC LIMIT ?
    """, (limit,)).fetchall()

def q_pass_rate_by_university_course(conn, limit=20):
    # Group by university (reliable counts: ~80 results per university)
    # For course-level, use q_pass_rate_by_course()
    return conn.execute("""
        SELECT university_name, COUNT(*) AS results,
               SUM(CASE WHEN pass_fail_status='Pass' THEN 1 ELSE 0 END) AS passed,
               ROUND(100.0*SUM(CASE WHEN pass_fail_status='Pass' THEN 1 ELSE 0 END)/COUNT(*),1) AS pass_pct,
               ROUND(AVG(percentage),1) AS avg_percentage
        FROM university_results
        GROUP BY university_name
        HAVING COUNT(*)>=10 ORDER BY pass_pct ASC LIMIT ?
    """, (limit,)).fetchall()

def q_pass_rate_by_course(conn, limit=20):
    return conn.execute("""
        SELECT course_name, COUNT(*) AS results,
               SUM(CASE WHEN pass_fail_status='Pass' THEN 1 ELSE 0 END) AS passed,
               ROUND(100.0*SUM(CASE WHEN pass_fail_status='Pass' THEN 1 ELSE 0 END)/COUNT(*),1) AS pass_pct,
               ROUND(AVG(percentage),1) AS avg_percentage
        FROM university_results
        GROUP BY course_name HAVING COUNT(*)>=20
        ORDER BY pass_pct ASC LIMIT ?
    """, (limit,)).fetchall()

def q_atkt_backlog_students(conn, limit=20):
    return conn.execute("""
        SELECT DISTINCT r.student_id, r.student_name, r.college_name, r.course_name, r.semester,
               r.exam_id, h.hall_ticket_number, h.hall_ticket_status
        FROM university_exam_registrations r
        LEFT JOIN hall_tickets h ON h.registration_id=r.registration_id
        WHERE r.is_reappearing_atkt_backlog='Yes'
        ORDER BY r.student_name LIMIT ?
    """, (limit,)).fetchall()

def q_eligible_but_fee_pending(conn, limit=20):
    """College level: eligible for exam but exam fee not paid or hall ticket not issued."""
    return conn.execute("""
        SELECT ce.student_id, ce.student_name, ce.roll_number, ce.college_name,
               ce.course_name, ce.semester, ce.subject_name,
               ce.attendance_percentage, ce.eligibility_status,
               ce.examination_fee_status, ce.hall_ticket_status
        FROM college_exams ce
        WHERE ce.eligibility_status='Eligible'
          AND (ce.examination_fee_status='Pending' OR ce.hall_ticket_status!='Issued')
        ORDER BY ce.attendance_percentage DESC LIMIT ?
    """, (limit,)).fetchall()

def q_faculty_workload(conn, limit=15):
    return conn.execute("""
        SELECT f.faculty_id, f.faculty_name, f.college_name, f.department, f.designation,
               f.years_of_experience, f.salary,
               COUNT(m.mapping_id) AS subjects_mapped,
               GROUP_CONCAT(m.subject_paper_name, '; ') AS subjects
        FROM faculty f LEFT JOIN faculty_course_mapping m ON m.faculty_id=f.faculty_id
        GROUP BY f.faculty_id ORDER BY subjects_mapped DESC, f.years_of_experience DESC LIMIT ?
    """, (limit,)).fetchall()

def q_department_faculty_cost(conn):
    return conn.execute("""
        SELECT department, COUNT(*) AS faculty_count,
               ROUND(AVG(salary),0) AS avg_salary, SUM(salary) AS total_salary_cost,
               ROUND(AVG(years_of_experience),1) AS avg_experience,
               SUM(CASE WHEN employment_type='Permanent' THEN 1 ELSE 0 END) AS permanent,
               SUM(CASE WHEN employment_type='Contract' THEN 1 ELSE 0 END) AS contract
        FROM faculty GROUP BY department ORDER BY faculty_count DESC
    """).fetchall()

def q_top_performers(conn, limit=15):
    return conn.execute("""
        SELECT student_id, student_name, university_name, course_name, semester,
               COUNT(*) AS subjects, ROUND(AVG(percentage),1) AS avg_pct,
               MAX(percentage) AS best_pct, SUM(CASE WHEN pass_fail_status='Fail' THEN 1 ELSE 0 END) AS fails
        FROM university_results
        GROUP BY student_id HAVING COUNT(*)>=2
        ORDER BY avg_pct DESC LIMIT ?
    """, (limit,)).fetchall()

def q_low_attendance_at_risk(conn, limit=20):
    return conn.execute("""
        SELECT student_id, student_name, college_name, course_name, semester,
               subject_name, attendance_percentage, internal_marks,
               eligibility_status, result_status, reappearing_subject_details
        FROM college_exams
        WHERE attendance_percentage < 75
        ORDER BY attendance_percentage ASC LIMIT ?
    """, (limit,)).fetchall()

def q_course_demand(conn):
    return conn.execute("""
        SELECT c.course_id, c.course_name, c.department, c.intake_capacity,
               c.current_student_strength,
               ROUND(100.0*c.current_student_strength/NULLIF(c.intake_capacity,0),1) AS fill_pct,
               (SELECT COUNT(*) FROM students s WHERE s.course_id=c.course_id) AS enrolled_in_sample,
               c.total_course_fee
        FROM courses c ORDER BY fill_pct DESC LIMIT 20
    """).fetchall()

def q_staff_by_department_college(conn, college_id):
    return conn.execute("""
        SELECT department, COUNT(*) AS staff_count,
               ROUND(AVG(salary),0) AS avg_salary,
               SUM(CASE WHEN status='Active' THEN 1 ELSE 0 END) AS active
        FROM staff WHERE college_id=? GROUP BY department ORDER BY staff_count DESC
    """, (college_id,)).fetchall()

def q_students_with_fees_and_results(conn, student_id):
    return conn.execute("""
        SELECT s.student_id, s.student_name, s.course_enrolled,
               f.outstanding_pending_fee, f.payment_status,
               (SELECT COUNT(*) FROM university_results r WHERE r.student_id=s.student_id AND r.pass_fail_status='Fail') AS failed_subjects,
               (SELECT ROUND(AVG(percentage),1) FROM university_results r WHERE r.student_id=s.student_id) AS avg_university_pct,
               (SELECT COUNT(*) FROM college_exams ce WHERE ce.student_id=s.student_id AND ce.eligibility_status='Not Eligible') AS ineligible_count
        FROM students s LEFT JOIN student_fees f ON f.student_id=s.student_id
        WHERE s.student_id=?
    """, (student_id,)).fetchone()
def q_scholarship_vs_performance(conn):
    """13. Compare academic performance and attendance of scholarship vs non-scholarship students."""
    return conn.execute("""
        SELECT s.scholarship_status,
               COUNT(DISTINCT s.student_id) AS student_count,
               ROUND(AVG(ur.percentage), 1) AS avg_exam_pct,
               SUM(CASE WHEN ur.pass_fail_status = 'Fail' THEN 1 ELSE 0 END) AS total_subject_fails
        FROM students s
        JOIN university_results ur ON s.student_id = ur.student_id
        GROUP BY s.scholarship_status
        ORDER BY avg_exam_pct DESC
    """).fetchall()


def q_subject_failure_hotspots(conn, limit=10):
    """14. Identify subjects/papers with the highest failure rates across universities."""
    return conn.execute("""
        SELECT subject_code, subject_name, course_name,
               COUNT(*) AS total_appeared,
               SUM(CASE WHEN pass_fail_status = 'Fail' THEN 1 ELSE 0 END) AS fail_count,
               ROUND(100.0 * SUM(CASE WHEN pass_fail_status = 'Fail' THEN 1 ELSE 0 END) / COUNT(*), 1) AS fail_rate_pct,
               ROUND(AVG(percentage), 1) AS avg_marks_pct
        FROM university_results
        GROUP BY subject_code, subject_name, course_name
        HAVING COUNT(*) >= 5
        ORDER BY fail_rate_pct DESC, fail_count DESC
        LIMIT ?
    """, (limit,)).fetchall()


def q_attendance_vs_marks_correlation(conn):
    """15. Group students into attendance brackets to see impact on exam pass rates."""
    return conn.execute("""
        SELECT CASE
                   WHEN a.attendance_percentage >= 85 THEN '85%+ (High)'
                   WHEN a.attendance_percentage >= 75 THEN '75% - 84% (Safe)'
                   WHEN a.attendance_percentage >= 60 THEN '60% - 74% (Warning)'
                   ELSE 'Below 60% (Critical)'
               END AS attendance_band,
               COUNT(DISTINCT ur.student_id) AS students,
               ROUND(AVG(ur.percentage), 1) AS avg_percentage,
               ROUND(100.0 * SUM(CASE WHEN ur.pass_fail_status = 'Pass' THEN 1 ELSE 0 END) / COUNT(*), 1) AS pass_rate_pct
        FROM attendance a
        JOIN university_results ur ON a.student_id = ur.student_id
        GROUP BY attendance_band
        ORDER BY avg_percentage DESC
    """).fetchall()


def q_overloaded_faculty(conn, min_subjects=3):
    """16. Find Permanent vs Contract faculty teaching above threshold subjects and their salary per subject."""
    return conn.execute("""
        SELECT f.faculty_id, f.faculty_name, f.department, f.employment_type,
               f.salary, COUNT(fs.subject_code) AS assigned_subjects,
               ROUND(f.salary * 1.0 / NULLIF(COUNT(fs.subject_code), 0), 0) AS cost_per_subject
        FROM faculty f
        JOIN faculty_subjects fs ON f.faculty_id = fs.faculty_id
        GROUP BY f.faculty_id
        HAVING COUNT(fs.subject_code) >= ?
        ORDER BY assigned_subjects DESC, f.salary DESC
    """, (min_subjects,)).fetchall()


def q_college_fee_recovery_efficiency(conn, limit=10):
    """17. Rank colleges by percentage of total billed fees actually collected."""
    return conn.execute("""
        SELECT college_name,
               COUNT(DISTINCT student_id) AS students,
               SUM(total_fee) AS total_billed,
               SUM(paid_fee) AS total_collected,
               SUM(pending_fee) AS total_pending,
               ROUND(100.0 * SUM(paid_fee) / NULLIF(SUM(total_fee), 0), 1) AS collection_rate_pct
        FROM fee_records
        GROUP BY college_name
        ORDER BY collection_rate_pct ASC, total_pending DESC
        LIMIT ?
    """, (limit,)).fetchall()


def q_repeat_backlog_students(conn, min_fails=2, limit=15):
    """18. Students failing 2 or more subjects in the same semester who need remedial mentoring."""
    return conn.execute("""
        SELECT ur.student_id, ur.student_name, ur.college_name, ur.course_name, ur.semester,
               COUNT(*) AS subjects_taken,
               SUM(CASE WHEN ur.pass_fail_status = 'Fail' THEN 1 ELSE 0 END) AS failed_subjects,
               GROUP_CONCAT(CASE WHEN ur.pass_fail_status = 'Fail' THEN ur.subject_name END, ', ') AS failed_subject_list
        FROM university_results ur
        GROUP BY ur.student_id, ur.semester
        HAVING failed_subjects >= ?
        ORDER BY failed_subjects DESC, ur.student_name ASC
        LIMIT ?
    """, (min_fails, limit)).fetchall()


def q_senior_contract_faculty_gap(conn, min_exp=8):
    """19. Experienced Contract faculty (8+ yrs) vs Permanent pay gap by department."""
    return conn.execute("""
        SELECT department,
               employment_type,
               COUNT(*) AS senior_staff_count,
               ROUND(AVG(years_of_experience), 1) AS avg_exp,
               ROUND(AVG(salary), 0) AS avg_salary
        FROM faculty
        WHERE years_of_experience >= ?
        GROUP BY department, employment_type
        ORDER BY department, employment_type
    """, (min_exp,)).fetchall()


def q_grace_marks_candidates(conn, passing_mark=40, margin=5, limit=15):
    """20. Borderline failed papers within 5 marks of passing (revaluation/grace mark candidates)."""
    return conn.execute("""
        SELECT student_id, student_name, university_name, course_name, semester,
               subject_name, marks_obtained, (? - marks_obtained) AS marks_needed
        FROM university_results
        WHERE pass_fail_status = 'Fail'
          AND marks_obtained >= (? - ?)
        ORDER BY marks_needed ASC, student_name ASC
        LIMIT ?
    """, (passing_mark, passing_mark, margin, limit)).fetchall()

def demo(conn):
    print("\n=== 1. Top 10 Colleges by Students ===")
    for r in q_top_colleges_by_students(conn, 10):
        print(dict(r))
    print("\n=== 2. Fee Defaulters (>=20000 outstanding) ===")
    for r in q_fee_defaulters(conn, 20000, 5):
        print(dict(r))
    print("\n=== 3. Fee Collection by College (Top Outstanding) ===")
    for r in q_fee_collection_by_college(conn, 5):
        print(dict(r))
    print("\n=== 4. Lowest Pass Rate by University ===")
    for r in q_pass_rate_by_university_course(conn, 5):
        print(dict(r))
    print("\n=== 4b. Lowest Pass Rate by Course ===")
    for r in q_pass_rate_by_course(conn, 5):
        print(dict(r))
    print("\n=== 5. ATKT / Backlog Students ===")
    for r in q_atkt_backlog_students(conn, 5):
        print(dict(r))
    print("\n=== 6. Eligible but Fee Pending / Hall Ticket Not Issued ===")
    for r in q_eligible_but_fee_pending(conn, 5):
        print(dict(r))
    print("\n=== 7. Faculty Workload (most subjects mapped) ===")
    for r in q_faculty_workload(conn, 5):
        print(dict(r))
    print("\n=== 8. Department Faculty Cost ===")
    for r in q_department_faculty_cost(conn):
        print(dict(r))
    print("\n=== 9. Top Performers (University Results) ===")
    for r in q_top_performers(conn, 5):
        print(dict(r))
    print("\n=== 10. Low Attendance At-Risk ===")
    for r in q_low_attendance_at_risk(conn, 5):
        print(dict(r))
    print("\n=== 11. Course Demand (Fill %) ===")
    for r in q_course_demand(conn):
        print(dict(r))
    print("\n=== 12. Table Counts ===")
    print(table_counts(conn))



if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--load", action="store_true", help="Load CSVs into SQLite")
    ap.add_argument("--demo", action="store_true", help="Run demo complex queries")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--csv-dir", default=str(DEFAULT_CSV_DIR))
    args = ap.parse_args()
    if args.load:
        print(f"Loading CSVs from {args.csv_dir} -> {args.db}")
        print(load_all(args.db, args.csv_dir))
    if args.demo:
        conn = get_connection(args.db)
        demo(conn)
        conn.close()
    if not args.load and not args.demo:
        ap.print_help()
