"""Quellen-/Seiten-Trefferquote, ohne Modellaufrufe oder Statistik-Nebeneffekte."""
import argparse
import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from backend.knowledge import KnowledgeStore
from backend.models import SearchRequest, SearchText


class TestQuestion(BaseModel):
    __test__ = False
    model_config = ConfigDict(extra='forbid')
    id: str = Field(min_length=1)
    frage: SearchText
    quelle: str = Field(min_length=1)
    seite: int = Field(ge=1, strict=True)


def load_questions(path: Path) -> list[TestQuestion]:
    cases = TypeAdapter(list[TestQuestion]).validate_python(yaml.safe_load(path.read_text(encoding='utf-8')))
    if not cases or len({c.id for c in cases}) != len(cases):
        raise ValueError('Mindestens eine Testfrage und eindeutige IDs sind erforderlich.')
    return cases


def run_evaluation(store: KnowledgeStore, cases: list[TestQuestion], top_k: int = 5) -> dict:
    if not cases or store.page_count() == 0:
        raise ValueError('Testfragen und eine befüllte Wissensbasis sind erforderlich.')
    results = []
    for case in cases:
        hits = store.search(SearchRequest(query=case.frage, limit=top_k)).hits
        found = any(h.source.filename == case.quelle and h.source.page == case.seite for h in hits)
        results.append({'id': case.id, 'erwartet': {'quelle': case.quelle, 'seite': case.seite},
                        'gefunden': found, 'treffer': [{'quelle': h.source.filename, 'seite': h.source.page} for h in hits]})
    matched = sum(r['gefunden'] for r in results)
    return {'gesamt': len(cases), 'treffer': matched, 'trefferquote': matched/len(cases),
            'top_k': top_k, 'ergebnisse': results,
            'hinweis': 'Retrieval-Regressionstest: richtige Datei UND PDF-Seite in Top-k. Keine Messung medizinischer oder generativer Antwortqualität.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fragen', type=Path, default=Path('wissen/testfragen.yaml'))
    parser.add_argument('--db', type=Path, default=Path('.local/knowledge.sqlite'))
    parser.add_argument('--top-k', type=int, choices=range(1,11), default=5)
    parser.add_argument('--min-quote', type=float, default=1.0)
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error('Wissensdatenbank fehlt; zuerst freigegebene Quellen importieren.')
    if not 0 <= args.min_quote <= 1:
        parser.error('--min-quote muss zwischen 0 und 1 liegen.')
    try:
        report = run_evaluation(KnowledgeStore(args.db), load_questions(args.fragen), args.top_k)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['trefferquote'] >= args.min_quote else 1)


if __name__ == '__main__':
    main()
