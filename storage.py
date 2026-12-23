"""SQLite persistence for local single-user experiments."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "currentcast.sqlite3"


@contextmanager
def connect():
    path = Path(os.environ.get("CURRENTCAST_DB", str(DEFAULT_DB)))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=10000")
    try:
        exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone()
        versions = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")} if exists else set()
        if not {1, 2}.issubset(versions):
            _migrate(connection)
        with connection:
            yield connection
    finally:
        connection.close()


def _migrate(connection):
    # Serialize migrations once; ordinary reads need no database write lock.
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL
    )""")
    connection.execute("""CREATE TABLE IF NOT EXISTS experiments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL,
        inputs_json TEXT NOT NULL,
        result_json TEXT NOT NULL
    )""")
    connection.execute("""CREATE TABLE IF NOT EXISTS error_reviews (
        target_time TEXT PRIMARY KEY,
        status TEXT NOT NULL CHECK(status IN ('investigating','reviewed')),
        note TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(experiments)")}
    if "model_sha256" not in columns:
        connection.execute("ALTER TABLE experiments ADD COLUMN model_sha256 TEXT")
    for version in (1, 2):
        connection.execute("INSERT OR IGNORE INTO schema_migrations(version,applied_at) VALUES(?,?)",
                           (version, datetime.now(timezone.utc).isoformat()))
    connection.commit()


def decode(row):
    return {"id": row["id"], "name": row["name"], "created_at": row["created_at"],
            "inputs": json.loads(row["inputs_json"]), "result": json.loads(row["result_json"]),
            "model_sha256": row["model_sha256"]}


def save(name, inputs, result):
    with connect() as db:
        cursor = db.execute("INSERT INTO experiments(name,created_at,inputs_json,result_json,model_sha256) VALUES(?,?,?,?,?)",
                            (name, datetime.now(timezone.utc).isoformat(),
                             json.dumps(inputs, allow_nan=False), json.dumps(result, allow_nan=False),
                             result["baseline"].get("model_sha256")))
        return decode(db.execute("SELECT * FROM experiments WHERE id=?", (cursor.lastrowid,)).fetchone())


def list_experiments():
    with connect() as db:
        return [decode(row) for row in db.execute("SELECT * FROM experiments ORDER BY id DESC LIMIT 100")]


def delete(experiment_id):
    with connect() as db:
        return db.execute("DELETE FROM experiments WHERE id=?", (experiment_id,)).rowcount > 0


def list_reviews():
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM error_reviews ORDER BY target_time DESC")]


def save_review(target_time, status, note):
    with connect() as db:
        db.execute("""INSERT INTO error_reviews(target_time,status,note,updated_at) VALUES(?,?,?,?)
                      ON CONFLICT(target_time) DO UPDATE SET status=excluded.status,
                      note=excluded.note,updated_at=excluded.updated_at""",
                   (target_time, status, note, datetime.now(timezone.utc).isoformat()))
        return dict(db.execute("SELECT * FROM error_reviews WHERE target_time=?", (target_time,)).fetchone())


def delete_review(target_time):
    with connect() as db:
        return db.execute("DELETE FROM error_reviews WHERE target_time=?", (target_time,)).rowcount > 0
