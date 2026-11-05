"""Lokaler PDF-Import: keine Netzabfragen, Upload-Endpunkte oder Modellaufrufe."""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from pypdf import PdfReader

from backend.knowledge import KnowledgeStore


def import_pdf(store: KnowledgeStore, path: Path, *, title: str, data_date: str | None = None) -> dict:
    if data_date is not None:
        date.fromisoformat(data_date)
    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    # Dateiname ist der stabile Import-Schlüssel; ein aktualisiertes PDF ersetzt
    # dieselbe Quelle. Keine lokalen Verzeichnisnamen in Metadaten übernehmen.
    document_id = hashlib.sha256(path.name.encode("utf-8")).hexdigest()[:24]
    reader = PdfReader(path)
    pages = [(i, (page.extract_text() or "").strip()) for i, page in enumerate(reader.pages, 1)]
    store.replace_document(document_id=document_id, title=title, filename=path.name,
                           sha256=sha256, pages=pages, data_date=data_date)
    return {"filename": path.name, "sha256": sha256,
            "indexed_pages": sum(bool(text) for _, text in pages),
            "empty_pages": [i for i, text in pages if not text]}


def main():
    parser = argparse.ArgumentParser(description="Öffentlich freigegebene PDF-Unterlagen seitenweise importieren")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--db", type=Path, default=Path(".local/knowledge.sqlite"))
    parser.add_argument("--data-date", help="Belegter Dokumentstand als JJJJ-MM-TT; andernfalls unbekannt")
    args = parser.parse_args()
    if not args.pdf.is_file():
        parser.error("PDF-Datei nicht gefunden")
    print(json.dumps(import_pdf(KnowledgeStore(args.db), args.pdf, title=args.title, data_date=args.data_date), ensure_ascii=False))


if __name__ == "__main__":
    main()
