import sqlite3
import json
from contextlib import contextmanager
from pathlib import Path

class Store:
    def __init__(self, path: Path):
        self.path = path
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS documents(
              id TEXT PRIMARY KEY, session_id TEXT NOT NULL, filename TEXT NOT NULL,
              pages INTEGER NOT NULL, chunks INTEGER NOT NULL, digest TEXT NOT NULL,
              UNIQUE(session_id,digest));
            CREATE TABLE IF NOT EXISTS messages(
              id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
              role TEXT NOT NULL, content TEXT NOT NULL,
              mode TEXT NOT NULL, sources_json TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def session_exists(self, session_id):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM sessions WHERE id=?", (session_id,)).fetchone() is not None

    def documents(self, session_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT id,filename,pages,chunks FROM documents WHERE session_id=? ORDER BY rowid", (session_id,))]

    def history(self, session_id):
        with self.connect() as db:
            rows = db.execute("SELECT role,content,mode,sources_json FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 12", (session_id,)).fetchall()
            return [{"role":row["role"],"content":row["content"],"mode":row["mode"],"sources":json.loads(row["sources_json"])} for row in reversed(rows)]

    def add_turn(self, session_id, question, answer, mode, sources):
        with self.connect() as db:
            db.executemany("INSERT INTO messages(session_id,role,content,mode,sources_json) VALUES(?,?,?,?,?)", [
                (session_id, "user", question, mode, "[]"), (session_id, "assistant", answer, mode, json.dumps(sources))])
