# 02 · SQLite, synthetic student data and CSV imports

[← Project setup](01_Project_Setup.md) · [Overview](Overview.md) · [Document processing →](03_Document_Processing.md)

**Current status.** The [application repository](../) contains four validated CSVs and the generator, validator, loader and tests. On a fresh checkout, use Step 2 to create it from the CSVs.

| Programme | Admissions (8 each) | Results semester | Courses |
|---|---|---:|---|
| B.Tech CSE | 2023, 2024 | 4 | CS201 Data Structures, CS202 Operating Systems, CS203 Database Systems |
| M.Tech CSE | 2024, 2025 | 2 | MCS201 Advanced Algorithms, MCS202 Machine Learning, MCS203 Distributed Systems |

M.Tech edge cases mirror the B.Tech ones on MCS201, carried by S1017–S1024. The course codes and names are illustrative, not taken from DTU's published scheme.

All 32 identities are fictional. The [data card](../reports/data_card.md) records generation settings, corrections and limitations. The [validation report](../reports/validation.txt) lists every boundary case.

## Step 1. Verify the files without changing SQLite

From the application repository with the [Python environment](01_Project_Setup.md) active, run the following. These commands work offline. Validation uses an in-memory database and the tests use temporary files.

```bash
python -m scripts.validate_students --dir data/synthetic
python -m unittest -v
```

Expect 32 students, 6 courses, 96 attendance pairs and 100 results with zero violations. The 100 attempts include 96 regular exams and 4 supplementary passes. The [tests](../tests/test_students.py) cover replay, duplicate keys, invalid values, rollback, reserved judge IDs, storage settings and example records.

The full-cohort validator checks Annex C headers and types, references, programme matches, mark ranges, component sums, result consistency, permitted identifiers and outstanding backlogs. It also checks attendance counts, scenario coverage and supplementary histories. Use this validator for the generated cohort. Judge CSVs can contain fewer rows and different grading rules.

## Step 2. Check the database or create it once

Check the target path first. The [connection helper](../backend/db.py) uses `data/university.sqlite` under the repository by default. An exported `DATA_DIR` changes the runtime directory. The loader also accepts `--db PATH` for an individual import.

```bash
python -c 'from backend.db import DB; print(DB, "exists" if DB.is_file() else "missing")'
```

**Fresh checkout only.** If the file is missing, run the following once. The loader creates the tables from [backend/schema.sql](../backend/schema.sql) and validates the cohort in one transaction. A repeated import fails on duplicate keys. Keep the existing database intact.

```bash
python -m scripts.load_students --dir data/synthetic --synthetic
```

**Inspect an existing database.** This read-only check prints table counts and verifies database integrity. The last two counts are zero before official document ingestion. Judge imports can increase the first four counts.

```bash
python - <<'PY'
import sqlite3
from contextlib import closing
from backend.db import DB, TABLES

with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
    db.execute("PRAGMA foreign_keys = ON")
    for table in (*TABLES, "sources", "rule_registry"):
        print(table, db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
PY
```

### Annex C fields and relationships

| File or table | Fields |
|---|---|
| [students.csv](../data/synthetic/students.csv) | `student_id, full_name, programme, batch_year, current_semester, cgpa, active_backlogs` |
| [courses.csv](../data/synthetic/courses.csv) | `course_code, course_name, programme, semester, credits` |
| [attendance.csv](../data/synthetic/attendance.csv) | `student_id, course_code, classes_held, classes_attended` |
| [results.csv](../data/synthetic/results.csv) | `student_id, course_code, exam_session, exam_type, internal_marks, external_marks, total_marks, max_marks, result` |
| `rule_registry` | `rule_id, description, parameter, operator, value, scope_programmes, scope_batches, effective_from, effective_to, source_doc_id, source_section` |

Use `backend.db.connect()` for each unit of work. It enables foreign keys and returns rows with named columns. Close connections when finished. Store attendance once per student and course. Results have two extra key fields, `exam_session` and `exam_type`. Joining these tables before summing attendance can count a course twice.

## Step 3. Check the boundary cases

The [scenario file](../data/synthetic_scenarios.json) supplies fictional cutoffs for testing. The practice lab uses 31/40 for S1001. **The application fixture uses 30/40 for S1001.** Keep those expectations separate.

| Student | Record | Expected check |
|---|---|---|
| S1001 | CS201, 30/40 classes, 40/100 marks | Exactly 75% and exactly at the test pass mark |
| S1002 | CS201, 29/40 classes | 72.5%, one class short |
| S1003 | CS201, 39/100 marks | One mark short |
| S1004 | CS201, absent | Preserve `ABSENT` even with internal marks |
| S1005 | CS201, 25/40 classes | Preserve `DETAINED` |
| S1006 | CS201 and CS202 failed | Two active backlogs |
| S1007 | CGPA 7.00 | Exactly at the test placement cutoff |
| S1008 | CS201, May 2025 regular 31, July 2025 supplementary 83 | Retain both attempts, zero active backlogs |

Until [Guide 03](03_Document_Processing.md) supplies official sources, only the recorded counts and marks support factual answers. Keep the test thresholds out of `rule_registry`. When verified rules arrive, review the test scenarios and data card against their programme, batch and dates.

## Step 4. Reproduce or regenerate the cohort

**Offline replay.** The [generator](../scripts/generate_students.py) reads the four accepted [request and response records](../prompts/). Compare all four CSVs in an isolated directory.

```bash
scratch="$(mktemp -d)"
python -m scripts.generate_students --replay --out "$scratch/csv"
python -m scripts.validate_students --dir "$scratch/csv"
diff -r data/synthetic "$scratch/csv"
python -m scripts.load_students --dir "$scratch/csv" --synthetic --db "$scratch/rebuilt.sqlite"
```

A successful `diff` prints nothing. This rehearsal leaves the working database and source CSVs unchanged.

**New local generation.** Use this option only to create a new candidate set. With Ollama running and `qwen2.5:3b-instruct` available, give the generator a fresh directory for both records and output.

```bash
run="$(mktemp -d)"
python -m scripts.generate_students --records "$run/prompts" --out "$run/csv"
python -m scripts.validate_students --dir "$run/csv" > "$run/validation.txt"
cat "$run/validation.txt"
```

Qwen proposed names, CGPA and three arrays per profile for attendance and marks. Three [early attempts](../prompts/rejected/) returned single-word names. A stricter JSON schema and an example corrected the format. Four batches of eight passed the revised schema. Python assigned keys and courses, enforced the planned boundaries and derived totals, outcomes and backlogs. The local generator permits up to three attempts per batch. Review each new run. If you adopt it, update the CSVs, recorded calls, report and data card together.

## Step 5. Load judge records

Place the judge's UTF-8 CSVs in `data/test_students/`. The [loader](../scripts/load_students.py) reads the supplied files from the four-file list above. Parent records can already exist. Include new student or course definitions before referencing a new ID.

```bash
python scripts/load_students.py --dir data/test_students
```

Use the same `DATA_DIR` as the API. Omit `--synthetic` for judge batches. The loader accepts IDs S9000–S9999 and course codes starting with JDG. It checks headers, keys, programme consistency, counts, sums and mark ranges. It preserves the supplied grades without applying the fictional grading rules. An invalid row or duplicate key rolls back the batch. The loader ignores all policy files.

To rehearse the import and rollback without touching the working database, run these tests.

```bash
python -m unittest -v tests.test_students.StudentTests.test_judge_append tests.test_students.StudentTests.test_rollback_on_last_row
```

**Next integration check.** Once [the full API](08_FastAPI_Backend.md) is running, import a fresh judge student and confirm that the next authorised request sees the record without a restart. The existing tests verify SQLite visibility through another connection.

---

[← Project setup](01_Project_Setup.md) · [Overview](Overview.md) · [Document processing →](03_Document_Processing.md)
