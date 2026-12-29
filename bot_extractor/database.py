import sqlite3
from pathlib import Path
from datetime import datetime, timezone

class UserDatabase:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                starts INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_scans_user ON scans(user_id);
            """)
    def _connect(self):
        con=sqlite3.connect(self.path, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        return con
    def register(self, user):
        now=datetime.now(timezone.utc).isoformat()
        with self._connect() as con:
            con.execute("""INSERT INTO users(user_id,username,first_name,first_seen,last_seen,starts)
                VALUES(?,?,?,?,?,1)
                ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,
                first_name=excluded.first_name,last_seen=excluded.last_seen,starts=users.starts+1""",
                (user.id,user.username,user.first_name or "",now,now))
    def touch(self, user):
        now=datetime.now(timezone.utc).isoformat()
        with self._connect() as con:
            con.execute("""INSERT INTO users(user_id,username,first_name,first_seen,last_seen)
                VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,first_name=excluded.first_name,last_seen=excluded.last_seen""",
                (user.id,user.username,user.first_name or "",now,now))
    def record_scan(self, user, kind):
        self.touch(user)
        with self._connect() as con:
            con.execute("INSERT INTO scans(user_id,kind,created_at) VALUES(?,?,?)",
                        (user.id,kind,datetime.now(timezone.utc).isoformat()))
    def stats(self):
        with self._connect() as con:
            users=con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            scans=con.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
            active=con.execute("SELECT COUNT(*) FROM users WHERE last_seen >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-7 days')").fetchone()[0]
            kinds=con.execute("SELECT kind,COUNT(*) FROM scans GROUP BY kind ORDER BY COUNT(*) DESC").fetchall()
            return users,active,scans,kinds
