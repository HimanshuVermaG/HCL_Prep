"""Atomic CSV loader. Supports both module and script invocation."""
import argparse
import csv
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.db import DB, ROOT, TABLES, columns, connect, initialize


def import_rows(db, folder, *, require_all=False, check_row=None):
    """Caller owns the transaction. Keep collecting row errors for a single report."""
    errors, counts = [], {}
    for table in TABLES:
        path = folder / f"{table}.csv"
        if not path.is_file():
            if require_all:
                errors.append(f"{path.name}: file missing")
            continue
        fields = columns(db, table)
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            if sorted(reader.fieldnames or []) != sorted(fields):
                errors.append(f"{path.name}: expected columns {', '.join(fields)}")
                continue
            counts[table] = 0
            for row in reader:
                key = "/".join(row.get(k) or "" for k in ("student_id", "course_code") if k in row)
                try:
                    if None in row or any(not (v or "").strip() for v in row.values()):
                        raise ValueError("missing, blank or extra value")
                    values = [row[k].strip() for k in fields]
                    if table == "courses" and not db.execute(
                        "SELECT 1 FROM students WHERE programme=? LIMIT 1", (values[2],)
                    ).fetchone():
                        raise ValueError("programme has no matching student")
                    if table in ("attendance", "results"):
                        pair = db.execute("""SELECT s.programme, c.programme FROM students s, courses c
                                              WHERE s.student_id=? AND c.course_code=?""", values[:2]).fetchone()
                        if not pair:
                            raise ValueError("unknown student or course")
                        if pair[0] != pair[1]:
                            raise ValueError("student and course programmes differ")
                    if check_row:
                        check_row(table, row)
                    placeholders = ",".join("?" for _ in fields)
                    db.execute(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({placeholders})", values)
                    counts[table] += 1
                except (ValueError, sqlite3.IntegrityError) as exc:
                    errors.append(f"{path.name}:{reader.line_num} [{key}] {exc}")
    if not sum(counts.values()) and not errors:
        errors.append("No data in the four supported CSV files")
    if errors:
        raise ValueError("\n".join(errors))
    return counts


def load(folder, path=DB, *, synthetic=False):
    folder = Path(folder)
    synthetic = synthetic or folder.resolve() == (ROOT / "data/synthetic").resolve()
    with closing(connect(path)) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            if synthetic:
                from scripts.validate_students import check_fixture, check_cohort
                counts = import_rows(db, folder, require_all=True, check_row=check_fixture)
                check_cohort(db)
            else:
                counts = import_rows(db, folder)
        return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--synthetic", action="store_true", help="Check the full synthetic cohort and its test cutoffs")
    args = parser.parse_args()
    try:
        print("Inserted", load(args.dir, args.db, synthetic=args.synthetic))
    except (csv.Error, ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"Import failed. No rows committed.\n{exc}")
