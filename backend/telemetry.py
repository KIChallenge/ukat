"""Only tool name, fixed topic, result count and UTC timestamp are persisted."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from backend.privacy import TOPICS

ALLOWED_TOPICS = frozenset(TOPICS) | {'sonstiges','wissen','recht','leistungen','formulare','profil','dokumente'}


class Telemetry:
    def __init__(self, path: Path, tool_names):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.tool_names = frozenset(tool_names)
        with closing(self.connect()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS tool_queries (
                zeitpunkt TEXT NOT NULL, tool_name TEXT NOT NULL,
                thema TEXT NOT NULL, trefferzahl INTEGER NOT NULL CHECK(trefferzahl>=0))''')

    def connect(self):
        db=sqlite3.connect(self.path,timeout=10)
        db.row_factory=sqlite3.Row
        return db

    def record(self, tool_name: str, topic: str, hits: int):
        # There is deliberately no arguments/question/value parameter.
        if tool_name not in self.tool_names or topic not in ALLOWED_TOPICS:
            raise ValueError('Unknown telemetry metadata.')
        if type(hits) is not int or hits < 0:
            raise ValueError('Invalid hit count.')
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO tool_queries VALUES (?,?,?,?)',
                (datetime.now(timezone.utc).isoformat(),tool_name,topic,hits))

    def statistics(self):
        with closing(self.connect()) as db:
            total=db.execute('SELECT count(*) FROM tool_queries').fetchone()[0]
            missing=db.execute("SELECT count(*) FROM tool_queries WHERE tool_name='search_knowledge' AND trefferzahl=0").fetchone()[0]
            topics=db.execute("""SELECT thema,count(*) AS anzahl,
                sum(tool_name='search_knowledge' AND trefferzahl=0) AS ohne_treffer
                FROM tool_queries GROUP BY thema ORDER BY anzahl DESC,thema""").fetchall()
            gaps=db.execute("""SELECT tool_name,thema,count(*) AS anzahl,max(zeitpunkt) AS zuletzt
                FROM tool_queries WHERE tool_name='search_knowledge' AND trefferzahl=0
                GROUP BY tool_name,thema ORDER BY anzahl DESC,thema LIMIT 50""").fetchall()
            recent=db.execute('SELECT * FROM tool_queries ORDER BY rowid DESC LIMIT 50').fetchall()
        return {'gesamt':total,'ohne_treffer':missing,'themen':[dict(r) for r in topics],
            'wissensluecken':[dict(r) for r in gaps],'letzte_abfragen':[dict(r) for r in recent],
            'quelle':'Lokales anonymes Werkzeugprotokoll.',
            'hinweis':'Nur Toolname, festes Thema, Trefferzahl und UTC-Zeit. Keine Argumente, Formularwerte, Originalfragen oder Kontokennungen. Wissenslücken zählen nur erfolgreiche search_knowledge-Aufrufe ohne Treffer.'}
