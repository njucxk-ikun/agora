"""SQLite stores a snapshot after each event. Calls never hold a transaction."""

import json
import sqlite3
import time
import uuid
from pathlib import Path
from contextlib import closing, contextmanager

ROOT = Path(__file__).resolve().parents[1]


def uid():
    return uuid.uuid4().hex[:16]


def now():
    return round(time.time() * 1000)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > 5:
                raise RuntimeError("数据库需要更高版本的 Agora")
            if version == 0:
                conn.executescript(
                    (ROOT / "migrations/001.sql").read_text(encoding="utf-8-sig")
                )
            if version < 2:
                conn.executescript(
                    (ROOT / "migrations/002.sql").read_text(encoding="utf-8-sig")
                )
            if version < 3:
                conn.executescript(
                    (ROOT / "migrations/003.sql").read_text(encoding="utf-8-sig")
                )
            if version < 4:
                conn.executescript(
                    (ROOT / "migrations/004.sql").read_text(encoding="utf-8-sig")
                )
            if version < 5:
                row = conn.execute("SELECT body FROM settings WHERE id=1").fetchone()
                if row:
                    settings = json.loads(row[0])
                    settings["limit"] = None
                    conn.execute(
                        "UPDATE settings SET body=? WHERE id=1",
                        (json.dumps(settings, ensure_ascii=False),),
                    )
                conn.executescript(
                    (ROOT / "migrations/005.sql").read_text(encoding="utf-8-sig")
                )
            conn.execute(
                "UPDATE activity SET state='interrupted' WHERE state='running'"
            )
            if not conn.execute("SELECT id FROM projects LIMIT 1").fetchone():
                conn.execute(
                    "INSERT INTO projects VALUES(?,?,?)", (uid(), "研究工作区", now())
                )

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as conn, conn:
            conn.execute("PRAGMA foreign_keys=ON")
            yield conn

    def projects(self):
        with self.db() as c:
            return [
                dict(id=i, name=n)
                for i, n in c.execute(
                    "SELECT id,name FROM projects ORDER BY created DESC"
                )
            ]

    def project(self, name):
        key = uid()
        with self.db() as c:
            c.execute("INSERT INTO projects VALUES(?,?,?)", (key, name, now()))
        return key

    def save(self, t):
        with self.db() as c:
            c.execute(
                """INSERT INTO runs(id,project,created,body) VALUES(?,?,?,?) ON CONFLICT(id)
                DO UPDATE SET body=excluded.body""",
                (
                    t["id"],
                    t["project"],
                    t["created"],
                    json.dumps(t, ensure_ascii=False),
                ),
            )

    def all(self):
        with self.db() as c:
            return [
                json.loads(row[0])
                for row in c.execute(
                    "SELECT body FROM runs WHERE mission_id IS NULL ORDER BY created DESC"
                )
            ]

    def settings(self):
        with self.db() as c:
            row = c.execute("SELECT body FROM settings WHERE id=1").fetchone()
            return json.loads(row[0]) if row else {}

    def configure(self, config):
        with self.db() as c:
            c.execute(
                "INSERT OR REPLACE INTO settings VALUES(1,?)", (json.dumps(config),)
            )
