import sqlite3
from contextlib import closing
from pathlib import Path

from packages.contracts import ROOT, SCHEMA_VERSION


def create_database(path: Path, profile: str) -> None:
    script = (ROOT / {"management": "management.sql", "knowledge": "knowledge.sql"}[profile]).read_text(
        encoding="utf-8"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=False)
    try:
        with closing(sqlite3.connect(path)) as database:
            database.executescript(script)
            if database.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,):
                raise ValueError("SQLITE_SCHEMA_MISMATCH")
            if database.execute("SELECT json_valid('[]')").fetchone() != (1,):
                raise ValueError("SQLITE_JSON_UNAVAILABLE")
    except BaseException:
        path.unlink()
        raise
