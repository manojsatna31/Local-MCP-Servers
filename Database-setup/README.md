# College & University Data - SQLite Ready

## What's inside
- 14 separate CSV files in `csv/` - one per entity
- `college_university.db` - SQLite DB already loaded (44 MB)
- `load_and_query.py` - Loader + retrieval toolkit (simple + complex queries)

## Counts
| File / Table | Rows |
|---|---|
| colleges.csv | 1600 |
| universities.csv | 220 |
| courses.csv | 125 |
| departments.csv | 7163 |
| students.csv | 25000 |
| faculty.csv | 14000 |
| faculty_course_mapping.csv | 18500 |
| staff.csv | 9500 |
| university_exams.csv | 4198 |
| university_exam_registrations.csv | 18000 |
| hall_tickets.csv | 18000 |
| university_results.csv | 18000 |
| student_fees.csv | 25000 |
| college_exams.csv | 30000 |

Total: ~191,381 rows

## Quick Start
```bash
# Reload from CSVs (if you edit CSVs)
python load_and_query.py --load

# Load + run 12 demo complex queries
python load_and_query.py --load --demo

# Only demo on existing DB
python load_and_query.py --demo
```

## In Python
```python
from load_and_query import load_all, get_connection, q_fee_defaulters, q_top_colleges_by_students

load_all()  # reload
conn = get_connection()
print(q_fee_defaulters(conn, min_outstanding=20000, limit=10))
print(q_top_colleges_by_students(conn, 10))
```

## Complex queries included
1. Top colleges by students + student-faculty ratio
2. Declared vs actual counts (data quality)
3. Fee defaulters (outstanding >= 20000)
4. Fee collection by college (collected / outstanding / scholarship / collection %)
5. Pass rate by university & by course
6. ATKT / Backlog students with hall ticket status
7. Eligible but fee pending / hall ticket not issued
8. Faculty workload (subjects mapped)
9. Department faculty cost (avg salary, permanent vs contract)
10. Top performers (avg %)
11. Low attendance at-risk (<75%)
12. Course demand (intake vs strength, fill %)
13. Staff by department per college
14. Student 360 view: fees + failed subjects + avg % + ineligible count

## Schema notes
- All IDs are TEXT primary keys: COL..., UNI..., CRS..., STU..., FAC..., STF..., etc.
- Foreign keys: students.college_id -> colleges, faculty.college_id -> colleges,
  faculty_course_mapping.faculty_id -> faculty, registrations.exam_id/student_id, etc.
- Indexes on college_id, course, status, outstanding fee, student_id for fast joins.
