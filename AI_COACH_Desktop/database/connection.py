from contextlib import contextmanager
from pathlib import Path
import sqlite3

from ..core.config_manager import RESOURCE_ROOT
from ..core.sport_registry import SPORTS


class Database:
    def __init__(self, storage):
        self.storage = Path(storage).resolve()
        self.path = self.storage / "database" / "ai_coach.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("BEGIN IMMEDIATE")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                sql = (RESOURCE_ROOT / "database/migrations/001_initial.sql").read_text(encoding="utf-8-sig")
                for statement in sql.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("PRAGMA user_version=1")
            elif version != 1:
                raise RuntimeError(f"Phiên bản cơ sở dữ liệu chưa được hỗ trợ ({version}).")
            conn.executemany("INSERT OR IGNORE INTO sports VALUES (?,?)", ((k, v["name"]) for k, v in SPORTS.items()))
            conn.executemany("INSERT OR IGNORE INTO exercises VALUES (?,?,?)",
                             ((e, k, p["name"]) for k, v in SPORTS.items() for e, p in v["exercises"].items()))

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def rows(self, sql, params=()):
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, params)]

