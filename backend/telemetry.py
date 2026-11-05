"""Anonyme Themenstatistik. Niemals rohe Fragen oder Nutzerkennungen persistieren."""
from contextlib import closing
from datetime import datetime, timezone

from backend.knowledge import KnowledgeStore
from backend.privacy import topic_summary


class Telemetry:
    def __init__(self, store: KnowledgeStore):
        self.store = store
        with closing(store.connect()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS abfrageprotokoll (
                zeitpunkt TEXT NOT NULL, thema TEXT NOT NULL,
                frage_kurz TEXT NOT NULL, trefferzahl INTEGER NOT NULL CHECK(trefferzahl>=0))''')

    def record(self, question: str, hits: int) -> None:
        topic, summary = topic_summary(question)
        with closing(self.store.connect()) as db, db:
            db.execute('INSERT INTO abfrageprotokoll VALUES (?,?,?,?)',
                       (datetime.now(timezone.utc).isoformat(), topic, summary, hits))

    def statistics(self) -> dict:
        with closing(self.store.connect()) as db:
            total = db.execute('SELECT count(*) FROM abfrageprotokoll').fetchone()[0]
            missing = db.execute('SELECT count(*) FROM abfrageprotokoll WHERE trefferzahl=0').fetchone()[0]
            topics = db.execute('''SELECT thema,count(*) AS anzahl,sum(trefferzahl=0) AS ohne_treffer
                FROM abfrageprotokoll GROUP BY thema ORDER BY anzahl DESC,thema''').fetchall()
            gaps = db.execute('''SELECT thema,frage_kurz,count(*) AS anzahl,max(zeitpunkt) AS zuletzt
                FROM abfrageprotokoll WHERE trefferzahl=0 GROUP BY thema,frage_kurz
                ORDER BY anzahl DESC,thema LIMIT 50''').fetchall()
            recent = db.execute('''SELECT zeitpunkt,thema,frage_kurz,trefferzahl
                FROM abfrageprotokoll ORDER BY rowid DESC LIMIT 50''').fetchall()
        return {'gesamt': total, 'ohne_treffer': missing, 'themen': [dict(r) for r in topics],
                'wissensluecken': [dict(r) for r in gaps], 'letzte_abfragen': [dict(r) for r in recent],
                'quelle': 'Lokales anonymes Abfrageprotokoll; nur REST-/MCP-Fachabfragen, keine internen Suchläufe.',
                'hinweis': 'Frage_kurz ist eine feste Themenzusammenfassung. Freitext, Namen, SV-Nummern, Geburtsdaten, IPs und Nutzerkennungen werden nicht in dieser Statistik gespeichert.'}
