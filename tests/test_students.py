import csv
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from shutil import copytree

from backend.db import ROOT, TABLES, connect, initialize
from scripts.generate_students import profiles, assemble, write_csv
from scripts.load_students import load

DATA = ROOT / "data/synthetic"


class StudentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db.sqlite"
        self.folder = Path(tmp.name) / "csv"
        copytree(DATA, self.folder)
        self.db = self.enterContext(closing(connect(self.path)))
        initialize(self.db)

    def edit(self, table, row, **updates):
        path = self.folder / (table + ".csv")
        with path.open() as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        rows[row].update(updates)
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=reader.fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    def test_configured_storage_and_explicit_database(self):
        target = self.path.parent / "runtime"
        env = dict(os.environ, DATA_DIR=str(target))
        command = [sys.executable, "-m", "scripts.load_students", "--dir", str(DATA)]
        subprocess.run(command, cwd=ROOT, env=env, check=True, capture_output=True)
        with closing(connect(target / "university.sqlite")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM students").fetchone()[0], 32)
        subprocess.run(command + ["--db", str(self.path)], cwd=ROOT, env=env,
                       check=True, capture_output=True)
        self.assertEqual(self.db.execute("SELECT count(*) FROM attendance").fetchone()[0], 96)

    def test_fixture_boundaries_and_attempts(self):
        load(DATA, self.path, synthetic=True)
        for sid, expected in (("S1001", 30), ("S1002", 29)):
            row = self.db.execute("SELECT classes_attended, classes_held FROM attendance "
                                  "WHERE student_id=? AND course_code='CS201'", (sid,)).fetchone()
            self.assertEqual(tuple(row), (expected, 40))
        attempts = self.db.execute("SELECT exam_type, total_marks, result FROM results "
                                   "WHERE student_id='S1008' AND course_code='CS201' ORDER BY exam_type")
        self.assertEqual([tuple(r) for r in attempts],
                         [("REGULAR", 31, "FAIL"), ("SUPPLEMENTARY", 83, "PASS")])

    def test_reproduce(self):
        replay = list(profiles(ROOT / "prompts", True))
        write_csv(assemble(replay), self.folder)
        for csv_path in DATA.glob("*.csv"):
            self.assertEqual(csv_path.read_bytes(), (self.folder / csv_path.name).read_bytes())

    def test_complete_and_duplicate(self):
        counts = load(DATA, self.path, synthetic=True)
        self.assertEqual(counts, dict(students=32, courses=6, attendance=96, results=100))
        with self.assertRaisesRegex(ValueError, "UNIQUE"):
            load(DATA, self.path)
        self.assertEqual(self.db.execute("SELECT count(*) FROM results").fetchone()[0], 100)
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_rollback_on_last_row(self):
        self.edit("results", -1, course_code="UNLISTED")
        with self.assertRaisesRegex(ValueError, "results.csv:101.*unknown"):
            load(self.folder, self.path)
        for table in TABLES:
            self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    def test_reject_bad_values(self):
        cases = [("students", dict(cgpa="11")), ("students", dict(student_id="S9001")),
                 ("attendance", dict(classes_attended="41")), ("attendance", dict(course_code="MCS201")),
                 ("results", dict(total_marks="1")), ("results", dict(result="FAIL")),
                 ("results", dict(external_marks="-1")), ("students", dict(active_backlogs="9"))]
        for table, updates in cases:
            with self.subTest(table=table, updates=updates):
                copytree(DATA, self.folder, dirs_exist_ok=True)
                self.edit(table, 0, **updates)
                with self.assertRaises(ValueError):
                    load(self.folder, self.path, synthetic=True)
                self.assertEqual(self.db.execute("SELECT count(*) FROM students").fetchone()[0], 0)

    def test_judge_append(self):
        load(DATA, self.path, synthetic=True)
        samples = {
            "students": "S9001,Judge Fixture,B.Tech CSE,2024,5,7.1,0",
            "courses": "JDG1,Test Course,B.Tech CSE,4,3",
            "attendance": "S9001,JDG1,40,34\nS9001,CS201,40,31",
            "results": "S9001,JDG1,2026-MAY,REGULAR,12,22,34,100,FAIL\n"
                       "S9001,JDG1,2026-JUL,SUPPLEMENTARY,12,45,57,100,PASS",
        }
        for name, rows in samples.items():
            path = self.folder / (name + ".csv")
            path.write_text(path.read_text().splitlines()[0] + "\n" + rows + "\n")
        (self.folder / "rule_registry.csv").write_text("rule_id\nNOT-A-RULE\n")
        load(self.folder, self.path)
        self.assertEqual(self.db.execute("SELECT count(*) FROM results WHERE student_id='S9001'").fetchone()[0], 2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM rule_registry").fetchone()[0], 0)
