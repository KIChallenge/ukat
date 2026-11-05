"""Private per-session store for form drafts (personal data).

Kept strictly apart from the public knowledge DB and the search index. Every
read is scoped to the caller's session; another session's draft behaves like
an unknown one. Drafts expire after `ttl_hours` (default 24) and are purged on
every access. This is a hackathon stand-in until real sign-in exists: the
session id comes from the calling backend, never from the model.
"""

from __future__ import annotations

import datetime as dt
import json
import secrets
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts (
  draft_id TEXT PRIMARY KEY, session TEXT NOT NULL, form_id TEXT NOT NULL, revision INTEGER NOT NULL,
  inputs TEXT NOT NULL, filename TEXT NOT NULL, file_ref TEXT NOT NULL, pdf BLOB NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS drafts_session ON drafts(session);
"""


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class PrivateStore:
    def __init__(self, path: Path, ttl_hours: int = 24):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.ttl = dt.timedelta(hours=ttl_hours)
        self.lock = threading.Lock()

    def _purge(self) -> None:
        self.conn.execute("DELETE FROM drafts WHERE updated_at < ?", ((_now() - self.ttl).isoformat(),))

    def get_draft(self, session: str, draft_id: str) -> dict | None:
        with self.lock:
            self._purge()
            row = self.conn.execute("SELECT * FROM drafts WHERE draft_id=? AND session=?", (draft_id, session)).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["inputs"] = json.loads(d["inputs"])
            return d

    def get_pdf(self, session: str, ref: str) -> tuple[str, bytes] | None:
        """Download by draft_id or file_ref, scoped to the session."""
        with self.lock:
            self._purge()
            row = self.conn.execute("SELECT filename, pdf FROM drafts WHERE (draft_id=? OR file_ref=?) AND session=?",
                                    (ref, ref, session)).fetchone()
            return (row["filename"], row["pdf"]) if row else None

    def save_draft(self, session: str, form_id: str, inputs: dict, filename: str, pdf: bytes,
                   draft_id: str | None = None) -> dict:
        with self.lock:
            self._purge()
            now = _now().isoformat()
            file_ref = "f_" + secrets.token_hex(8)
            if draft_id:
                row = self.conn.execute("SELECT revision, created_at FROM drafts WHERE draft_id=? AND session=?",
                                        (draft_id, session)).fetchone()
                revision, created = (row["revision"] + 1, row["created_at"]) if row else (1, now)
            else:
                draft_id, revision, created = "d_" + secrets.token_hex(8), 1, now
            self.conn.execute(
                "INSERT OR REPLACE INTO drafts VALUES (?,?,?,?,?,?,?,?,?,?)",
                (draft_id, session, form_id, revision, json.dumps(inputs, ensure_ascii=False), filename, file_ref, pdf,
                 created, now))
            self.conn.commit()
            return {"draft_id": draft_id, "revision": revision, "file_ref": file_ref}

    def delete_session(self, session: str) -> int:
        with self.lock:
            cur = self.conn.execute("DELETE FROM drafts WHERE session=?", (session,))
            self.conn.commit()
            return cur.rowcount
