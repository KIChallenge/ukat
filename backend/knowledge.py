import re
import sqlite3
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path

from backend.models import InventoryEntry, InventoryRequest, InventoryResponse, SearchHit, SearchRequest, SearchResponse, Source

# Häufige Fragewörter sollen relevante Fachbegriffe nicht verdrängen.
STOP_WORDS = frozenset("ich möchte moechte wie was wer wo und oder die der das ein eine einen einem mit für fuer von zu zur zum auf im in ist sind kann benötige benoetige brauche bitte welche welches welcher welchen welchem muss müssen muessen habe haben hat du sie wir mir mich uns es gibt umfasst den dem des nach an als am bei mein meine meiner meinen wird werden wurde soll sollen darf man".split())


class KnowledgeStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, filename TEXT NOT NULL,
                sha256 TEXT NOT NULL)""")
            db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(
                document_id UNINDEXED, page UNINDEXED, title, text,
                tokenize='unicode61 remove_diacritics 2')""")
            columns = {r['name'] for r in db.execute('PRAGMA table_info(documents)')}
            for column in ('data_date', 'imported_at'):
                if column not in columns:
                    db.execute(f'ALTER TABLE documents ADD COLUMN {column} TEXT')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def replace_document(self, *, document_id: str, title: str, filename: str,
                         sha256: str, pages: list[tuple[int, str]], data_date: str | None = None) -> None:
        """Ein Dokument atomar ersetzen; CLI-Import ist die einzige Schreibstelle."""
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM passages WHERE document_id = ?", (document_id,))
            db.execute("""INSERT OR REPLACE INTO documents
                       (id,title,filename,sha256,data_date,imported_at) VALUES (?,?,?,?,?,?)""",
                       (document_id, title, filename, sha256, data_date, datetime.now(timezone.utc).isoformat()))
            db.executemany("INSERT INTO passages VALUES (?, ?, ?, ?)",
                           [(document_id, page, title, text) for page, text in pages if text.strip()])

    def page_count(self) -> int:
        with closing(self.connect()) as db:
            return db.execute("SELECT count(*) FROM passages").fetchone()[0]

    def search(self, request: SearchRequest) -> SearchResponse:
        words = dict.fromkeys(w.lower() for w in re.findall(r"[^\W_]+", request.query, re.UNICODE)
                              if len(w) >= 2 and w.lower() not in STOP_WORDS)
        if not words:
            return SearchResponse(query=request.query, hits=[])
        expression = " OR ".join(f'"{word}"*' for word in words)
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT d.id, d.title, d.filename, d.sha256, p.page,
                       snippet(passages, 3, '', '', ' … ', 48) AS excerpt
                FROM passages p JOIN documents d ON d.id = p.document_id
                WHERE passages MATCH ? ORDER BY bm25(passages), d.id, p.page LIMIT ?
            """, (expression, request.limit)).fetchall()
        return SearchResponse(query=request.query, hits=[
            SearchHit(title=r["title"], excerpt=r["excerpt"], source=Source(
                document_id=r["id"], filename=r["filename"], sha256=r["sha256"], page=int(r["page"])))
            for r in rows
        ])

    def inventory(self, request: InventoryRequest) -> InventoryResponse:
        with closing(self.connect()) as db:
            total = db.execute('SELECT count(*) FROM documents').fetchone()[0]
            rows = db.execute('''SELECT d.*, count(p.rowid) AS pages FROM documents d
                LEFT JOIN passages p ON p.document_id=d.id GROUP BY d.id
                ORDER BY d.filename, d.id LIMIT ? OFFSET ?''', (request.limit, request.offset)).fetchall()
        return InventoryResponse(gesamt=total, limit=request.limit, offset=request.offset, quellen=[
            InventoryEntry(document_id=r['id'], title=r['title'], filename=r['filename'],
                           sha256=r['sha256'], seiten_indexiert=r['pages'],
                           datenstand=r['data_date'], importiert_am=r['imported_at']) for r in rows])

    def document_pages(self, document_id: str) -> list[SearchHit]:
        with closing(self.connect()) as db:
            rows = db.execute('''SELECT d.*,p.page,p.text FROM documents d JOIN passages p
                ON p.document_id=d.id WHERE d.id=? ORDER BY cast(p.page AS INTEGER)''', (document_id,)).fetchall()
        return [SearchHit(title=r['title'], excerpt=r['text'], source=Source(
            document_id=r['id'], filename=r['filename'], sha256=r['sha256'], page=int(r['page']))) for r in rows]
