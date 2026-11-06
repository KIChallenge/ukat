"""Bounded browser-demo sessions and completed history, separate from telemetry.

Cookie and CSRF credentials are independent random tokens. Only their SHA-256
digests are persisted; the opaque principal identifies a session internally.
"""
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time


SESSION_SECONDS = 30 * 86400
MAX_SESSIONS = 500
MAX_TURNS = 30
MAX_ANSWER_BYTES = 32 * 1024
MAX_PLAN_BYTES = 16 * 1024
# Parked conversations of other chats in the same browser session (history, plan, form flow).
MAX_PARKED_CHATS = 10
CHAT_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
MAX_SENT = 50


def _now() -> float:
    return time.time()


def _digest(value) -> str | None:
    if not isinstance(value, str) or not 1 <= len(value) <= 128:
        return None
    try:
        return hashlib.sha256(value.encode('utf-8')).hexdigest()
    except UnicodeError:
        return None


class DemoStore:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.execute('PRAGMA secure_delete=ON')
        with self.conn:
            self.conn.executescript('''
                CREATE TABLE IF NOT EXISTS demo_sessions (
                    token_hash TEXT PRIMARY KEY, csrf_hash TEXT NOT NULL,
                    principal TEXT NOT NULL UNIQUE, expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    principal TEXT NOT NULL REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    frage TEXT NOT NULL, antwort TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS demo_turns_principal ON demo_turns(principal, id);
                CREATE TABLE IF NOT EXISTS demo_plans (
                    principal TEXT PRIMARY KEY REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    plan TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_form_flows (
                    principal TEXT PRIMARY KEY REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    flow TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_appointment_flows (
                    principal TEXT PRIMARY KEY REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    flow TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_active_chats (
                    principal TEXT PRIMARY KEY REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    chat TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_parked_chats (
                    principal TEXT NOT NULL REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    chat TEXT NOT NULL, state TEXT NOT NULL, parked_at REAL NOT NULL,
                    PRIMARY KEY (principal, chat)
                );
                CREATE TABLE IF NOT EXISTS demo_sent_documents (
                    id TEXT PRIMARY KEY,
                    principal TEXT NOT NULL REFERENCES demo_sessions(principal) ON DELETE CASCADE,
                    created REAL NOT NULL, record TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS demo_sent_principal ON demo_sent_documents(principal, created);
            ''')

    def _purge(self) -> None:
        # Start the write transaction before checking existence/capacity. This also
        # serializes append/revoke across separate connections to the same file.
        self.conn.execute('DELETE FROM demo_sessions WHERE expires_at <= ?', (_now(),))

    def create(self) -> tuple[str, str, str]:
        with self.lock, self.conn:
            self._purge()
            count = self.conn.execute('SELECT count(*) FROM demo_sessions').fetchone()[0]
            if count >= MAX_SESSIONS:
                raise ValueError('The demo session limit has been reached.')
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            principal = 'demo_' + secrets.token_hex(16)
            self.conn.execute('INSERT INTO demo_sessions VALUES (?,?,?,?)',
                (_digest(token), _digest(csrf), principal, _now() + SESSION_SECONDS))
            return token, csrf, principal

    def resolve(self, token: str) -> str | None:
        token_hash = _digest(token)
        if token_hash is None:
            return None
        with self.lock, self.conn:
            self._purge()
            row = self.conn.execute('SELECT principal FROM demo_sessions WHERE token_hash=?',
                                    (token_hash,)).fetchone()
            return row['principal'] if row else None

    def is_active(self, principal: str) -> bool:
        if _digest(principal) is None:
            return False
        with self.lock, self.conn:
            self._purge()
            return self.conn.execute('SELECT 1 FROM demo_sessions WHERE principal=?',
                                     (principal,)).fetchone() is not None

    def csrf_valid(self, token: str, csrf: str) -> bool:
        token_hash, csrf_hash = _digest(token), _digest(csrf)
        if token_hash is None or csrf_hash is None:
            return False
        with self.lock, self.conn:
            self._purge()
            row = self.conn.execute('SELECT csrf_hash FROM demo_sessions WHERE token_hash=?',
                                    (token_hash,)).fetchone()
            return bool(row and hmac.compare_digest(row['csrf_hash'], csrf_hash))

    def rotate_csrf(self, token: str) -> str | None:
        token_hash = _digest(token)
        if token_hash is None:
            return None
        with self.lock, self.conn:
            self._purge()
            csrf = secrets.token_urlsafe(32)
            updated = self.conn.execute('UPDATE demo_sessions SET csrf_hash=? WHERE token_hash=?',
                                         (_digest(csrf), token_hash)).rowcount
            return csrf if updated else None

    def history(self, principal: str) -> list[dict]:
        if _digest(principal) is None:
            return []
        with self.lock, self.conn:
            self._purge()
            rows = self.conn.execute('SELECT frage, antwort FROM demo_turns WHERE principal=? ORDER BY id',
                                     (principal,)).fetchall()
            return [{'frage': r['frage'], 'antwort': json.loads(r['antwort'])} for r in rows]

    def append(self, principal: str, frage: str, antwort: dict) -> bool:
        if (_digest(principal) is None or not isinstance(frage, str)
                or not 1 <= len(frage) <= 500 or not frage.strip() or not isinstance(antwort, dict)):
            return False
        try:
            frage.encode('utf-8')
            serialized = json.dumps(antwort, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            if len(serialized.encode('utf-8')) > MAX_ANSWER_BYTES:
                return False
        except (TypeError, ValueError, UnicodeError, RecursionError):
            return False
        with self.lock, self.conn:
            self._purge()
            if self.conn.execute('SELECT 1 FROM demo_sessions WHERE principal=?', (principal,)).fetchone() is None:
                return False
            self.conn.execute('INSERT INTO demo_turns (principal, frage, antwort) VALUES (?,?,?)',
                              (principal, frage, serialized))
            self.conn.execute('''DELETE FROM demo_turns WHERE principal=? AND id NOT IN (
                SELECT id FROM demo_turns WHERE principal=? ORDER BY id DESC LIMIT ?
            )''', (principal, principal, MAX_TURNS))
            return True

    def plan(self, principal: str) -> str | None:
        if _digest(principal) is None:
            return None
        with self.lock, self.conn:
            self._purge()
            row = self.conn.execute('SELECT plan FROM demo_plans WHERE principal=?', (principal,)).fetchone()
            return row['plan'] if row else None

    def save_plan(self, principal: str, plan: dict) -> bool:
        if _digest(principal) is None or not isinstance(plan, dict):
            return False
        try:
            serialized = json.dumps(plan, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        except (TypeError, ValueError, RecursionError):
            return False
        if len(serialized.encode('utf-8')) > MAX_PLAN_BYTES:
            return False
        with self.lock, self.conn:
            self._purge()
            if self.conn.execute('SELECT 1 FROM demo_sessions WHERE principal=?', (principal,)).fetchone() is None:
                return False
            self.conn.execute('INSERT INTO demo_plans VALUES (?,?) ON CONFLICT(principal) DO UPDATE SET plan=excluded.plan',
                              (principal, serialized))
            return True

    def _flow(self, table: str, principal: str) -> dict | None:
        if _digest(principal) is None:
            return None
        with self.lock, self.conn:
            self._purge()
            row = self.conn.execute(f'SELECT flow FROM {table} WHERE principal=?', (principal,)).fetchone()
        try:
            flow = json.loads(row['flow']) if row else None
        except ValueError:
            return None
        return flow if isinstance(flow, dict) else None

    def _save_flow(self, table: str, principal: str, flow: dict | None) -> None:
        if _digest(principal) is None:
            return
        with self.lock, self.conn:
            self._purge()
            if flow is None:
                self.conn.execute(f'DELETE FROM {table} WHERE principal=?', (principal,))
            elif self.conn.execute('SELECT 1 FROM demo_sessions WHERE principal=?', (principal,)).fetchone():
                self.conn.execute(f'INSERT INTO {table} VALUES (?,?) ON CONFLICT(principal) DO UPDATE SET flow=excluded.flow',
                                  (principal, json.dumps(flow, ensure_ascii=False)))

    # In-chat form preparation: which form, which step, which draft (no field values).
    def form_flow(self, principal: str) -> dict | None:
        return self._flow('demo_form_flows', principal)

    def save_form_flow(self, principal: str, flow: dict | None) -> None:
        self._save_flow('demo_form_flows', principal, flow)

    # Appointment flow: kind of doctor, place name and time of day (no address, no symptoms).
    def appointment_flow(self, principal: str) -> dict | None:
        return self._flow('demo_appointment_flows', principal)

    def save_appointment_flow(self, principal: str, flow: dict | None) -> None:
        self._save_flow('demo_appointment_flows', principal, flow)

    # One browser session, several chats: the live tables hold the conversation of the
    # active chat; switching parks it and restores the other one. Documents and drafts
    # belong to the session and are untouched.
    def _live_state(self, principal: str) -> dict | None:
        turns = [[r['frage'], r['antwort']] for r in self.conn.execute(
            'SELECT frage, antwort FROM demo_turns WHERE principal=? ORDER BY id', (principal,))]
        plan = self.conn.execute('SELECT plan FROM demo_plans WHERE principal=?', (principal,)).fetchone()
        flow = self.conn.execute('SELECT flow FROM demo_form_flows WHERE principal=?', (principal,)).fetchone()
        appointment = self.conn.execute('SELECT flow FROM demo_appointment_flows WHERE principal=?',
                                        (principal,)).fetchone()
        if not turns and plan is None and flow is None and appointment is None:
            return None
        return {'turns': turns, 'plan': plan['plan'] if plan else None, 'flow': flow['flow'] if flow else None,
                'appointment': appointment['flow'] if appointment else None}

    def _clear_live(self, principal: str) -> None:
        for table in ('demo_turns', 'demo_plans', 'demo_form_flows', 'demo_appointment_flows'):
            self.conn.execute(f'DELETE FROM {table} WHERE principal=?', (principal,))

    def switch_chat(self, principal: str, chat: str) -> bool:
        if _digest(principal) is None or not isinstance(chat, str) or not CHAT_ID.fullmatch(chat):
            return False
        with self.lock, self.conn:
            self._purge()
            if self.conn.execute('SELECT 1 FROM demo_sessions WHERE principal=?', (principal,)).fetchone() is None:
                return False
            row = self.conn.execute('SELECT chat FROM demo_active_chats WHERE principal=?', (principal,)).fetchone()
            active = row['chat'] if row else None
            if active == chat:
                return True
            state = self._live_state(principal)
            # Without a known owner (older sessions) the live conversation cannot be attributed: drop it.
            if active is not None and state is not None:
                self.conn.execute('INSERT INTO demo_parked_chats VALUES (?,?,?,?) ON CONFLICT(principal, chat) '
                                  'DO UPDATE SET state=excluded.state, parked_at=excluded.parked_at',
                                  (principal, active, json.dumps(state, ensure_ascii=False), _now()))
            self._clear_live(principal)
            parked = self.conn.execute('SELECT state FROM demo_parked_chats WHERE principal=? AND chat=?',
                                       (principal, chat)).fetchone()
            if parked is not None:
                restored = json.loads(parked['state'])
                self.conn.executemany('INSERT INTO demo_turns (principal, frage, antwort) VALUES (?,?,?)',
                                      [(principal, frage, antwort) for frage, antwort in restored['turns']])
                if restored['plan'] is not None:
                    self.conn.execute('INSERT INTO demo_plans VALUES (?,?)', (principal, restored['plan']))
                if restored['flow'] is not None:
                    self.conn.execute('INSERT INTO demo_form_flows VALUES (?,?)', (principal, restored['flow']))
                if restored.get('appointment') is not None:
                    self.conn.execute('INSERT INTO demo_appointment_flows VALUES (?,?)',
                                      (principal, restored['appointment']))
                self.conn.execute('DELETE FROM demo_parked_chats WHERE principal=? AND chat=?', (principal, chat))
            self.conn.execute('INSERT INTO demo_active_chats VALUES (?,?) ON CONFLICT(principal) '
                              'DO UPDATE SET chat=excluded.chat', (principal, chat))
            self.conn.execute('''DELETE FROM demo_parked_chats WHERE principal=? AND chat NOT IN (
                SELECT chat FROM demo_parked_chats WHERE principal=? ORDER BY parked_at DESC LIMIT ?
            )''', (principal, principal, MAX_PARKED_CHATS))
            return True

    def forget_chat(self, principal: str, chat: str) -> bool:
        """Delete one chat's conversation (history, plan, form and appointment flow); documents and drafts stay."""
        if _digest(principal) is None or not isinstance(chat, str) or not CHAT_ID.fullmatch(chat):
            return False
        with self.lock, self.conn:
            self._purge()
            self.conn.execute('DELETE FROM demo_parked_chats WHERE principal=? AND chat=?', (principal, chat))
            if self.conn.execute('SELECT 1 FROM demo_active_chats WHERE principal=? AND chat=?',
                                 (principal, chat)).fetchone():
                self._clear_live(principal)
                self.conn.execute('DELETE FROM demo_active_chats WHERE principal=?', (principal,))
            return True

    # "Gesendete Dokumente": demo submissions, metadata only (form, recipient, draft id; no field values).
    def sent_documents(self, principal: str) -> list[dict]:
        if _digest(principal) is None:
            return []
        with self.lock, self.conn:
            self._purge()
            rows = self.conn.execute('SELECT record FROM demo_sent_documents WHERE principal=? ORDER BY created DESC, rowid DESC',
                                     (principal,)).fetchall()
        out = []
        for row in rows:
            try:
                record = json.loads(row['record'])
            except ValueError:
                continue
            if isinstance(record, dict):
                out.append(record)
        return out

    def add_sent_document(self, principal: str, record: dict) -> bool:
        if _digest(principal) is None or not isinstance(record, dict) or not isinstance(record.get('id'), str):
            return False
        try:
            serialized = json.dumps(record, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        except (TypeError, ValueError, RecursionError):
            return False
        if len(serialized.encode('utf-8')) > MAX_PLAN_BYTES:
            return False
        with self.lock, self.conn:
            self._purge()
            if self.conn.execute('SELECT 1 FROM demo_sessions WHERE principal=?', (principal,)).fetchone() is None:
                return False
            self.conn.execute('INSERT INTO demo_sent_documents (id, principal, created, record) VALUES (?,?,?,?)',
                              (record['id'], principal, _now(), serialized))
            self.conn.execute('''DELETE FROM demo_sent_documents WHERE principal=? AND id NOT IN (
                SELECT id FROM demo_sent_documents WHERE principal=? ORDER BY created DESC, rowid DESC LIMIT ?
            )''', (principal, principal, MAX_SENT))
            return True

    def revoke(self, token: str) -> str | None:
        token_hash = _digest(token)
        if token_hash is None:
            return None
        with self.lock, self.conn:
            self._purge()
            row = self.conn.execute('SELECT principal FROM demo_sessions WHERE token_hash=?',
                                    (token_hash,)).fetchone()
            if row is None:
                return None
            self.conn.execute('DELETE FROM demo_sessions WHERE token_hash=?', (token_hash,))
            return row['principal']

    def close(self) -> None:
        with self.lock:
            self.conn.close()
