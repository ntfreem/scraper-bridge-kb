import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    start_url TEXT NOT NULL,
    settings TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS pages (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    url TEXT NOT NULL,
    depth INTEGER NOT NULL,
    parent_url TEXT,
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    http_status INTEGER,
    final_url TEXT,
    content_type TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL DEFAULT '',
    text_chars INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT,
    eligible INTEGER NOT NULL DEFAULT 0,
    rendered INTEGER NOT NULL DEFAULT 0,
    elapsed_ms INTEGER,
    fetched_at TEXT,
    UNIQUE (run_id, url)
);
CREATE INDEX IF NOT EXISTS idx_pages_run ON pages (run_id, seq);
"""

PAGE_LIST_COLUMNS = ("id, seq, url, depth, parent_url, status, reason, http_status, final_url, content_type, "
                     "title, text_chars, content_hash, eligible, rendered, elapsed_ms, fetched_at")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """SQLite file owned by the crawler. Calls are short and serialised by a lock."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)

    def _exec(self, sql: str, args=()):
        with self.lock:
            return self.conn.execute(sql, args)

    def _all(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def _one(self, sql: str, args=()) -> dict | None:
        rows = self._all(sql, args)
        return rows[0] if rows else None

    def recover_interrupted(self) -> int:
        cur = self._exec("UPDATE runs SET status='interrupted', finished_at=?, error='crawler restarted during the run' "
                         "WHERE status='running'", (now_iso(),))
        self._exec("UPDATE pages SET status='cancelled', reason='crawler restarted during the run' "
                   "WHERE status IN ('queued','fetching')")
        return cur.rowcount

    def create_run(self, start_url: str, settings: dict) -> str:
        run_id = str(uuid.uuid4())
        self._exec("INSERT INTO runs (id, start_url, settings, status, created_at) VALUES (?,?,?,?,?)",
                   (run_id, start_url, json.dumps(settings), "running", now_iso()))
        return run_id

    def finish_run(self, run_id: str, status: str, error: str = ""):
        self._exec("UPDATE runs SET status=?, error=?, finished_at=? WHERE id=?", (status, error, now_iso(), run_id))
        if status != "completed":
            self._exec("UPDATE pages SET status='cancelled', reason=? WHERE run_id=? AND status IN ('queued','fetching')",
                       ("crawl cancelled" if status == "cancelled" else f"crawl {status}", run_id))

    def _run_row(self, row: dict) -> dict:
        row["settings"] = json.loads(row["settings"])
        counts = {r["status"]: r["n"] for r in self._all(
            "SELECT status, count(*) AS n FROM pages WHERE run_id=? GROUP BY status", (row["id"],))}
        row["counts"] = counts
        row["total"] = sum(counts.values())
        row["eligible"] = self._one("SELECT count(*) AS n FROM pages WHERE run_id=? AND eligible=1", (row["id"],))["n"]
        return row

    def get_run(self, run_id: str) -> dict | None:
        row = self._one("SELECT * FROM runs WHERE id=?", (run_id,))
        return self._run_row(row) if row else None

    def list_runs(self) -> list[dict]:
        return [self._run_row(r) for r in self._all("SELECT * FROM runs ORDER BY created_at DESC LIMIT 200")]

    def delete_run(self, run_id: str) -> bool:
        return self._exec("DELETE FROM runs WHERE id=?", (run_id,)).rowcount > 0

    def add_page(self, run_id: str, url: str, depth: int, parent_url: str | None, status: str, reason: str = "") -> str:
        page_id = str(uuid.uuid4())
        with self.lock:
            seq = self.conn.execute("SELECT coalesce(max(seq), 0) + 1 FROM pages WHERE run_id=?", (run_id,)).fetchone()[0]
            self.conn.execute("INSERT INTO pages (id, run_id, seq, url, depth, parent_url, status, reason) "
                              "VALUES (?,?,?,?,?,?,?,?)", (page_id, run_id, seq, url, depth, parent_url, status, reason))
        return page_id

    def update_page(self, page_id: str, **fields):
        if fields:
            cols = ", ".join(f"{k}=?" for k in fields)
            self._exec(f"UPDATE pages SET {cols} WHERE id=?", (*fields.values(), page_id))

    def list_pages(self, run_id: str) -> list[dict]:
        return self._all(f"SELECT {PAGE_LIST_COLUMNS} FROM pages WHERE run_id=? ORDER BY seq", (run_id,))

    def in_flight(self, run_id: str) -> list[str]:
        return [r["url"] for r in self._all("SELECT url FROM pages WHERE run_id=? AND status='fetching' LIMIT 10", (run_id,))]

    def get_page(self, run_id: str, page_id: str) -> dict | None:
        return self._one("SELECT * FROM pages WHERE run_id=? AND id=?", (run_id, page_id))

    def get_pages(self, run_id: str, page_ids: list[str]) -> list[dict]:
        if not page_ids:
            return []
        marks = ",".join("?" * len(page_ids))
        return self._all(f"SELECT * FROM pages WHERE run_id=? AND id IN ({marks}) ORDER BY seq", (run_id, *page_ids))
