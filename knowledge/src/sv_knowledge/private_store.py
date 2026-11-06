"""Private per-session store for form drafts (personal data).

Kept strictly apart from the public knowledge DB and the search index. Every
read is scoped to the caller's session; another session's draft behaves like
an unknown one. Drafts expire after `ttl_hours` (default 24) and are purged on
every access. This is a hackathon stand-in until real sign-in exists: the
session id comes from the calling backend, never from the model.

User documents are the exception: they live under the scope ``user:<account>``
and are kept without expiry (prototype). A session linked to an account (see
``link_user``) also sees that account's documents, so list/extract tools and
form-evidence checks work across chats. Other accounts never see them.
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
CREATE TABLE IF NOT EXISTS persons (
  session TEXT NOT NULL, person_id TEXT NOT NULL, relationship TEXT NOT NULL, display_name TEXT NOT NULL,
  updated_at TEXT NOT NULL, PRIMARY KEY (session, person_id)
);
CREATE TABLE IF NOT EXISTS profile_values (
  session TEXT NOT NULL, person_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, origin TEXT NOT NULL,
  evidence TEXT, updated_at TEXT NOT NULL, PRIMARY KEY (session, person_id, key)
);
CREATE TABLE IF NOT EXISTS documents (
  document_id TEXT PRIMARY KEY, session TEXT NOT NULL, filename TEXT NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL,
  person_id TEXT, status TEXT NOT NULL, document_type TEXT, issued_at TEXT, issuer TEXT, page_count INTEGER,
  pages TEXT, facts TEXT, extractor TEXT, error TEXT, uploaded_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_session ON documents(session);
CREATE TABLE IF NOT EXISTS session_users (
  session TEXT PRIMARY KEY, owner TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""

USER_PREFIX = "user:"


def user_scope(owner: str) -> str:
    return USER_PREFIX + owner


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
        cutoff = (_now() - self.ttl).isoformat()
        for table in ("drafts", "persons", "profile_values", "session_users"):
            self.conn.execute(f"DELETE FROM {table} WHERE updated_at < ?", (cutoff,))
        # User documents are kept; only session-scoped uploads expire.
        self.conn.execute("DELETE FROM documents WHERE updated_at < ? AND session NOT LIKE ?",
                          (cutoff, USER_PREFIX + "%"))
        # Never leave a write transaction open on a read path (other connections would see "database is locked").
        self.conn.commit()

    def _scopes(self, session: str) -> tuple[str, ...]:
        row = self.conn.execute("SELECT owner FROM session_users WHERE session=?", (session,)).fetchone()
        return (session, user_scope(row["owner"])) if row else (session,)

    def link_user(self, session: str, owner: str) -> None:
        """Let a chat session see the documents of its signed-in account."""
        if not session or not owner or session.startswith(USER_PREFIX):
            return
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO session_users VALUES (?,?,?)", (session, owner, _now().isoformat()))
            self.conn.commit()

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
        """Remove every private record of a session (drafts, persons, profile, documents)."""
        with self.lock:
            n = 0
            for table in ("drafts", "persons", "profile_values", "documents", "session_users"):
                n += self.conn.execute(f"DELETE FROM {table} WHERE session=?", (session,)).rowcount
            self.conn.commit()
            return n

    # -- persons and profile ----------------------------------------------
    def persons(self, session: str) -> list[dict]:
        with self.lock:
            self._purge()
            if not self.conn.execute("SELECT 1 FROM persons WHERE session=? AND person_id='self'", (session,)).fetchone():
                self.conn.execute("INSERT INTO persons VALUES (?,?,?,?,?)", (session, "self", "self", "Ich", _now().isoformat()))
                self.conn.commit()
            people = [dict(r) for r in self.conn.execute(
                "SELECT person_id, relationship, display_name FROM persons WHERE session=? ORDER BY person_id != 'self', updated_at",
                (session,))]
            for p in people:
                p["values"] = [{"key": r["key"], "value": json.loads(r["value"]), "origin": r["origin"],
                                "updated_at": r["updated_at"]}
                               for r in self.conn.execute(
                                   "SELECT * FROM profile_values WHERE session=? AND person_id=? ORDER BY key",
                                   (session, p["person_id"]))]
            return people

    def create_person(self, session: str, relationship: str, display_name: str) -> str:
        with self.lock:
            person_id = "p_" + secrets.token_hex(6)
            self.conn.execute("INSERT INTO persons VALUES (?,?,?,?,?)",
                              (session, person_id, relationship, display_name, _now().isoformat()))
            self.conn.commit()
            return person_id

    def person_exists(self, session: str, person_id: str) -> bool:
        if person_id == "self":
            return True
        with self.lock:
            return bool(self.conn.execute("SELECT 1 FROM persons WHERE session=? AND person_id=?", (session, person_id)).fetchone())

    def set_values(self, session: str, person_id: str, items: list[tuple[str, object, str, dict | None]]) -> None:
        with self.lock:
            now = _now().isoformat()
            self.conn.executemany("INSERT OR REPLACE INTO profile_values VALUES (?,?,?,?,?,?,?)",
                                  [(session, person_id, k, json.dumps(v, ensure_ascii=False), o,
                                    json.dumps(e, ensure_ascii=False) if e else None, now) for k, v, o, e in items])
            self.conn.execute("UPDATE persons SET updated_at=? WHERE session=? AND person_id=?", (now, session, person_id))
            self.conn.commit()

    def profile_values(self, session: str, person_id: str) -> dict[str, object]:
        with self.lock:
            return {r["key"]: json.loads(r["value"]) for r in self.conn.execute(
                "SELECT key, value FROM profile_values WHERE session=? AND person_id=?", (session, person_id))}

    # -- documents ---------------------------------------------------------
    def add_document(self, session: str, filename: str, mime: str, data: bytes, person_id: str | None) -> str:
        with self.lock:
            self._purge()
            document_id = "doc_" + secrets.token_hex(8)
            now = _now().isoformat()
            self.conn.execute(
                "INSERT INTO documents (document_id, session, filename, mime, data, person_id, status, uploaded_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)", (document_id, session, filename, mime, data, person_id, "pending", now, now))
            self.conn.commit()
            return document_id

    def finish_document(self, document_id: str, result: dict | None, error: str | None = None,
                        status: str | None = None) -> None:
        with self.lock:
            now = _now().isoformat()
            if result is None:
                self.conn.execute("UPDATE documents SET status=?, error=?, updated_at=? WHERE document_id=?",
                                  (status or "failed", error, now, document_id))
            else:
                self.conn.execute(
                    "UPDATE documents SET status='ready', document_type=?, issued_at=?, issuer=?, page_count=?, pages=?,"
                    " facts=?, extractor=?, updated_at=? WHERE document_id=?",
                    (result["document_type"], result["issued_at"], result["issuer"], len(result["pages"]),
                     json.dumps(result["pages"], ensure_ascii=False), json.dumps(result["facts"], ensure_ascii=False),
                     result["extractor"], now, document_id))
            self.conn.commit()

    def drafts(self, session: str) -> list[dict]:
        """Draft metadata only (no inputs, no PDF bytes), oldest first."""
        with self.lock:
            self._purge()
            return [dict(r) for r in self.conn.execute(
                "SELECT draft_id, form_id, revision, updated_at FROM drafts WHERE session=? ORDER BY updated_at",
                (session,))]

    def documents(self, session: str) -> list[dict]:
        with self.lock:
            self._purge()
            scopes = self._scopes(session)
            return [dict(r) for r in self.conn.execute(
                "SELECT document_id, filename, document_type, issued_at, issuer, person_id, page_count, status, uploaded_at"
                f" FROM documents WHERE session IN ({','.join('?' * len(scopes))}) ORDER BY uploaded_at", scopes)]

    def document(self, session: str, document_id: str) -> dict | None:
        with self.lock:
            self._purge()
            scopes = self._scopes(session)
            row = self.conn.execute(f"SELECT * FROM documents WHERE session IN ({','.join('?' * len(scopes))})"
                                    " AND document_id=?", (*scopes, document_id)).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["pages"] = json.loads(d["pages"]) if d["pages"] else []
            d["facts"] = json.loads(d["facts"]) if d["facts"] else []
            return d
