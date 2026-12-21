"""Validate the complete synthetic cohort in a fresh, isolated SQLite database."""
import argparse
import csv
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.db import ROOT, connect, initialize
from scripts.load_students import import_rows

PLAN = json.loads((ROOT / "data/synthetic_scenarios.json").read_text())


def check_fixture(table, row):
    if row.get("student_id", "").startswith("S9") or row.get("course_code", "").upper().startswith("JDG"):
        raise ValueError("identifier reserved for judges")
    if table == "results":
        internal, external, total, maximum = (int(row[k]) for k in
            ("internal_marks", "external_marks", "total_marks", "max_marks"))
        if maximum != PLAN["max_marks"] or internal > 30 or external > 70:
            raise ValueError("expected component maxima 30 and 70 out of 100")
        if total != internal + external:
            raise ValueError("total differs from sum of marks")
        if row["result"] in ("ABSENT", "DETAINED"):
            if external:
                raise ValueError("absent or detained exam has external marks")
        elif row["result"] != ("PASS" if total >= PLAN["pass_marks"] else "FAIL"):
            raise ValueError("result inconsistent with test pass mark")


def check_cohort(db):
    errors = []
    def require(condition, message):
        if not condition:
            errors.append(message)

    groups = list(db.execute("""SELECT programme,batch_year,count(*) AS n FROM students
                                GROUP BY programme,batch_year ORDER BY programme,batch_year"""))
    require(sum(g["n"] for g in groups) >= 30, "need at least 30 students")
    require(len({g["programme"] for g in groups}) >= 2, "need two programmes")
    require(len({g["batch_year"] for g in groups}) >= 2, "need two batches")
    require(db.execute("SELECT count(*) FROM courses").fetchone()[0] >= 6, "need six courses")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "broken references")
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "integrity failure")
    edges = {key: [] for key in ("exact attendance", "one class below", "exact pass mark", "one mark below",
                                "absent", "detained", "multiple backlogs", "placement CGPA",
                                "cleared by supplementary")}
    for s in db.execute("SELECT * FROM students ORDER BY student_id"):
        sid = s["student_id"]
        if s["cgpa"] == PLAN["placement_cgpa"]:
            edges["placement CGPA"].append(sid)
        unresolved = 0
        codes = [r[0] for r in db.execute("SELECT course_code FROM courses WHERE programme=?",
                                         (s["programme"],))]
        require(len(codes) >= 3, f"{sid}: missing courses")
        for code in codes:
            key = f"{sid}/{code}"
            att = db.execute("SELECT classes_held,classes_attended FROM attendance WHERE student_id=? AND course_code=?",
                             (sid, code)).fetchone()
            regular = db.execute("SELECT * FROM results WHERE student_id=? AND course_code=? AND exam_type='REGULAR'",
                                 (sid, code)).fetchall()
            supp = db.execute("SELECT * FROM results WHERE student_id=? AND course_code=? AND exam_type='SUPPLEMENTARY'",
                              (sid, code)).fetchall()
            if not att or len(regular) != 1 or len(supp) > 1:
                errors.append(f"{key}: expected attendance, one regular and at most one supplementary")
                continue
            held, attended = att
            limit = held * PLAN["attendance_percent"]
            result = regular[0]
            label = result["result"]
            require((attended * 100 < limit) == (label == "DETAINED"), f"{key}: detention inconsistent with attendance")
            if attended * 100 == limit:
                edges["exact attendance"].append(key)
            if (attended + 1) * 100 == limit:
                edges["one class below"].append(key)
            if label == "PASS" and result["total_marks"] == PLAN["pass_marks"]:
                edges["exact pass mark"].append(key)
            if label == "FAIL" and result["total_marks"] == PLAN["pass_marks"] - 1:
                edges["one mark below"].append(key)
            if label in ("ABSENT", "DETAINED"):
                edges[label.lower()].append(key)
            if supp:
                require(label == "FAIL" and supp[0]["result"] == "PASS" and
                        supp[0]["internal_marks"] == result["internal_marks"] and
                        supp[0]["exam_session"] == result["exam_session"][:4] + "-JUL" and
                        result["exam_session"].endswith("-MAY"), f"{key}: invalid supplementary history")
                edges["cleared by supplementary"].append(key)
            elif label != "PASS":
                unresolved += 1
        require(unresolved == s["active_backlogs"], f"{sid}: expected {unresolved} active backlogs")
        if unresolved >= 2:
            edges["multiple backlogs"].append(sid)

    for case, examples in edges.items():
        require(examples, f"missing edge case: {case}")
    if errors:
        raise ValueError("\n".join(errors))
    return groups, edges


def validate(folder):
    with closing(connect(":memory:")) as db:
        initialize(db)
        counts = import_rows(db, folder, require_all=True, check_row=check_fixture)
        groups, edges = check_cohort(db)
        print("PASS | Annex C schema, keys, ranges, totals, outcomes, backlogs, coverage and SQLite integrity")
        print("Synthetic thresholds only |", PLAN["attendance_percent"], "% attendance |",
              PLAN["pass_marks"], "marks |", PLAN["placement_cgpa"], "CGPA")
        for table, n in counts.items():
            print(table, n)
        for group in groups:
            print(*group)
        for case, examples in edges.items():
            print(case, len(examples), ", ".join(examples))
        for row in db.execute("SELECT exam_type, result, count(*), min(total_marks), max(total_marks) FROM results GROUP BY exam_type,result"):
            print("exam type, outcome, count, min, max:", *row)
        print("Attendance min/mean/max %:", *db.execute("""
            WITH a AS (SELECT 100.0*classes_attended/classes_held p FROM attendance)
            SELECT min(p),round(avg(p),2),max(p) FROM a""").fetchone())
        print("CGPA min/mean/max:", *db.execute("SELECT min(cgpa), round(avg(cgpa),2),max(cgpa) FROM students").fetchone())
        print("Violations: 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT / "data/synthetic")
    try:
        validate(parser.parse_args().dir)
    except (csv.Error, ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"FAIL\n{exc}")
