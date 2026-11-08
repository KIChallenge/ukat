"""Per-user long-term memory (like ChatGPT/Claude "saved memories").

Short facts about a person are stored per user key (the frontend account id),
independent of chat sessions: every chat of the same user sees them. The
planner proposes facts to remember or forget; the user can also view, add and
delete entries directly.
"""
from pathlib import Path
import re
import sqlite3
import threading
import time

MAX_MEMORIES = 60
MAX_TEXT = 300
MAX_USER_KEY = 200


# Data minimisation: memory keeps short life-situation facts, never identifiers. Insurance numbers,
# IBANs, e-mail addresses and phone numbers belong to a form draft or the session profile only.
IDENTIFIER = re.compile(r'\b\d{4}\s?\d{6}\b|\b[A-Z]{2}\d{2}(?:\s?[0-9A-Z]{4}){3,7}\b|[\w.+-]+@[\w-]+\.[\w.]+|'
                        r'\b0\d{2,4}[ /-]?\d{5,8}\b|(?:\+|\b00)\d[\d /-]{7,}\d', re.I)


def sensitive(text: str, source: str) -> bool:
    """True if the entry must not be stored: identifiers always, illnesses unless the person asked."""
    if IDENTIFIER.search(text):
        return True
    if source == 'chat':
        from backend.vorsorge import ILLNESS
        return bool(ILLNESS.search(text))
    return False


def clean_text(value) -> str:
    text = ' '.join(value.split()) if isinstance(value, str) else ''
    return text[:MAX_TEXT].strip()


def valid_user(user) -> bool:
    return isinstance(user, str) and 1 <= len(user) <= MAX_USER_KEY and user.strip() == user


class MemoryStore:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript('''
                CREATE TABLE IF NOT EXISTS user_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_key TEXT NOT NULL,
                    text TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'chat',
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS user_memories_user ON user_memories(user_key, id);
                CREATE TABLE IF NOT EXISTS user_memory_summaries (
                    user_key TEXT PRIMARY KEY, summary TEXT NOT NULL, version INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_memory_versions (
                    user_key TEXT PRIMARY KEY, version INTEGER NOT NULL
                );
            ''')

    @staticmethod
    def _row(row) -> dict:
        return {'id': row['id'], 'text': row['text'], 'quelle': row['source'], 'erstellt': row['created_at']}

    def list(self, user: str) -> list[dict]:
        if not valid_user(user):
            return []
        with self.lock:
            rows = self.conn.execute('SELECT * FROM user_memories WHERE user_key=? ORDER BY id', (user,)).fetchall()
        return [self._row(r) for r in rows]

    def _add(self, user: str, text: str, source: str) -> dict | None:
        text = clean_text(text)
        if not text or sensitive(text, source):
            return None
        existing = self.conn.execute('SELECT * FROM user_memories WHERE user_key=? AND lower(text)=lower(?)',
                                     (user, text)).fetchone()
        if existing:
            return None
        cur = self.conn.execute('INSERT INTO user_memories (user_key, text, source, created_at) VALUES (?,?,?,?)',
                                (user, text, source, time.time()))
        # Keep the newest entries when the limit is exceeded.
        self.conn.execute('''DELETE FROM user_memories WHERE user_key=? AND id NOT IN (
            SELECT id FROM user_memories WHERE user_key=? ORDER BY id DESC LIMIT ?)''', (user, user, MAX_MEMORIES))
        self._bump(user)
        row = self.conn.execute('SELECT * FROM user_memories WHERE id=?', (cur.lastrowid,)).fetchone()
        return self._row(row) if row else None

    def _bump(self, user: str) -> None:
        self.conn.execute('''INSERT INTO user_memory_versions VALUES (?,1)
            ON CONFLICT(user_key) DO UPDATE SET version=version+1''', (user,))

    def version(self, user: str) -> int:
        with self.lock:
            row = self.conn.execute('SELECT version FROM user_memory_versions WHERE user_key=?', (user,)).fetchone()
        return row['version'] if row else 0

    def summary(self, user: str) -> str | None:
        """Cached summary, only if it matches the current memory version."""
        if not valid_user(user):
            return None
        with self.lock:
            row = self.conn.execute('''SELECT s.summary FROM user_memory_summaries s
                JOIN user_memory_versions v ON v.user_key=s.user_key AND v.version=s.version
                WHERE s.user_key=?''', (user,)).fetchone()
        return row['summary'] if row else None

    def save_summary(self, user: str, summary: str, version: int) -> None:
        if not valid_user(user):
            return
        with self.lock, self.conn:
            self.conn.execute('INSERT OR REPLACE INTO user_memory_summaries VALUES (?,?,?)', (user, summary, version))

    def update(self, user: str, memory_id: int, text: str) -> dict | None:
        text = clean_text(text)
        if not valid_user(user) or not text or sensitive(text, 'manuell'):
            return None
        with self.lock, self.conn:
            if not self.conn.execute('UPDATE user_memories SET text=? WHERE user_key=? AND id=?',
                                     (text, user, memory_id)).rowcount:
                return None
            self._bump(user)
            row = self.conn.execute('SELECT * FROM user_memories WHERE id=?', (memory_id,)).fetchone()
            return self._row(row)

    def add(self, user: str, text: str, source: str = 'manuell') -> dict | None:
        if not valid_user(user):
            return None
        with self.lock, self.conn:
            return self._add(user, text, source)

    def delete(self, user: str, memory_id: int) -> bool:
        if not valid_user(user):
            return False
        with self.lock, self.conn:
            deleted = self.conn.execute('DELETE FROM user_memories WHERE user_key=? AND id=?',
                                        (user, memory_id)).rowcount > 0
            if deleted:
                self._bump(user)
            return deleted

    def clear(self, user: str) -> int:
        if not valid_user(user):
            return 0
        with self.lock, self.conn:
            count = self.conn.execute('DELETE FROM user_memories WHERE user_key=?', (user,)).rowcount
            self.conn.execute('DELETE FROM user_memory_summaries WHERE user_key=?', (user,))
            self._bump(user)
            return count

    def apply(self, user: str, remember=(), forget=()) -> dict:
        """Apply planner changes atomically; returns what actually changed."""
        changes = {'gemerkt': [], 'vergessen': []}
        if not valid_user(user):
            return changes
        with self.lock, self.conn:
            for memory_id in forget:
                row = self.conn.execute('SELECT * FROM user_memories WHERE user_key=? AND id=?',
                                        (user, memory_id)).fetchone()
                if row:
                    self.conn.execute('DELETE FROM user_memories WHERE id=?', (memory_id,))
                    self._bump(user)
                    changes['vergessen'].append(row['text'])
            for text in remember:
                added = self._add(user, text, 'chat')
                if added:
                    changes['gemerkt'].append(added['text'])
        return changes

    def close(self) -> None:
        with self.lock:
            self.conn.close()
