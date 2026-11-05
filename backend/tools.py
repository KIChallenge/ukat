"""Gemeinsame belegte Fachfunktionen für REST und MCP, ohne LLM-Aufruf."""
import re
from pathlib import Path

from backend.knowledge import KnowledgeStore, STOP_WORDS
from backend.models import (ApplicationResponse, AuthorityResponse, Carrier, InventoryRequest,
                            SearchHit, SearchRequest)
from backend.telemetry import Telemetry

CARRIERS = {
    'ÖGK': r'\bÖGK\b|Österreichische\s+Gesundheitskasse',
    'SVS': r'\bSVS\b|Sozialversicherung\s+der\s+Selbständigen',
    'BVAEB': r'\bBVAEB\b|Versicherungsanstalt\s+öffentlich\s+Bediensteter',
    'Pensionsversicherung': r'\bPVA\b|\bPensionsversicherungsanstalt\b|\bPensionsversicherung\b',
    'AUVA': r'\bAUVA\b|Allgemeine\s+Unfallversicherungsanstalt',
}


# Allgemeine Antragswörter sind kein fachlicher Leistungsbezug.
FORM_WORDS = frozenset('antrag anträge antraege antrags formular formulare beantragen beantrage antragsformular vorbereiten vorbereitung unterlagen information informationen ausfüllen ausfuellen stellen pdf datei download dokumente dokument'.split())


def thematic_terms(text: str) -> set[str]:
    return {t.casefold() for t in re.findall(r'[^\W_]+', text)
            if len(t) >= 3 and t.casefold() not in STOP_WORDS | FORM_WORDS}


def title_matches(terms: set[str], title: str) -> bool:
    words = re.findall(r'[^\W_]+', title.casefold())
    return any(t == w or (len(t) >= 4 and w.startswith(t)) for t in terms for w in words)


def carriers_in(hits: list[SearchHit]) -> list[Carrier]:
    """Nur explizite positive Kontakt-/Zuständigkeitsbelege, keine bloßen Namen.

    Konservative Regeln: bei Negation oder unklarem Zusammenhang offenlassen.
    Die fachliche Zuordnung von Lebenssituationen muss die Knowledge Base prüfen.
    """
    carriers = {}
    for hit in hits:
        text = ' '.join(hit.excerpt.split())
        for sentence in re.split(r'(?<=[.!?])\s+', text):
            if re.search(r'\b(?:nicht|kein\w*|ohne)\b', sentence, re.I):
                continue
            if not re.search(r'zuständig|wenden|kontakt|einzureichen|einreichen|versicherungsträger', sentence, re.I):
                continue
            # Lange, nicht segmentierte PDF-Absätze sind als Zuordnung zu unsicher.
            if len(sentence) > 800:
                continue
            for name, pattern in CARRIERS.items():
                if name not in carriers and re.search(pattern, sentence, re.I):
                    carriers[name] = Carrier(name=name, beleg=hit.model_copy(update={'excerpt': sentence}))
    return list(carriers.values())


class ToolsService:
    def __init__(self, store: KnowledgeStore):
        self.store = store
        self.telemetry = Telemetry(store)

    def search(self, request: SearchRequest):
        result = self.store.search(request)
        self.telemetry.record(request.query, len(result.hits))
        return result

    def authority(self, situation: str) -> AuthorityResponse:
        hits = self.store.search(SearchRequest(query=situation, limit=10)).hits
        # Vollständiger Seitenkontext verhindert, dass ein Suchsnippet Negationen abschneidet.
        pages = { (h.source.document_id, h.source.page) for h in hits }
        evidence = [p for doc in dict.fromkeys(h.source.document_id for h in hits)
                    for p in self.store.document_pages(doc) if (doc, p.source.page) in pages]
        carriers = carriers_in(evidence)
        self.telemetry.record(situation, len(carriers))
        return AuthorityResponse(traeger=carriers, quellen=hits, offene_punkte=[
            'Versicherungsstatus und konkrete Leistung bei der belegten Stelle prüfen.'
            if carriers else 'Im Bestand ist keine zuständige Stelle ausreichend belegt. Versicherungsstatus und passende Quelle ergänzen.'])

    def application(self, concern: str) -> ApplicationResponse:
        hits = self.store.search(SearchRequest(query=concern, limit=10)).hits
        terms = thematic_terms(concern)
        forms = []
        for hit in hits:
            title = (hit.title + ' ' + Path(hit.source.filename).stem).lower()
            if re.search(r'antrag|formular', title) and title_matches(terms, title):
                if not any(f.source.document_id == hit.source.document_id for f in forms):
                    forms.append(hit.model_copy(update={'excerpt': hit.excerpt[:600]}))
        forms = forms[:5]
        documents = [p for f in forms for p in self.store.document_pages(f.source.document_id)]
        attachments = []
        for page in documents:
            match = re.search(r'ärztliche\s+Stellungnahme|Unterlagen|Beilage|Befunde', page.excerpt, re.I)
            if match:
                attachments.append(page.model_copy(update={'excerpt': page.excerpt[max(0,match.start()-80):match.end()+400]}))
        carriers = carriers_in(documents)
        open_items = []
        if not forms:
            open_items.append('Kein passendes Formular anhand seines Titels belegt. Knowledge Base ergänzen.')
        if not attachments:
            open_items.append('Erforderliche Unterlagen sind im gefundenen Bestand nicht ausreichend belegt.')
        if not carriers:
            open_items.append('Die zuständige Stelle ist noch zu klären; keine Stelle wird geraten.')
        self.telemetry.record(concern, len(forms[:5]))
        return ApplicationResponse(formulare=forms[:5], unterlagen=attachments[:10], stellen=carriers,
                                   quellen=forms[:5]+attachments[:10], offene_punkte=open_items)

    def inventory(self, request: InventoryRequest):
        return self.store.inventory(request)

    def statistics(self):
        return self.telemetry.statistics()
