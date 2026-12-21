"""SQLite storage shared by student imports and the application."""
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data").expanduser().resolve()
DB = DATA_DIR / "university.sqlite"
TABLES = ("students", "courses", "attendance", "results")


def connect(path=DB):
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(db):
    db.executescript((ROOT / "backend/schema.sql").read_text())


def columns(db, table):
    if table not in TABLES:
        raise ValueError("Only student data tables may be imported")
    return [row["name"] for row in db.execute(f"PRAGMA table_info({table})")]
