"""Verification shared by the rule-based and the LLM extractor.

A fact is kept only if:
- its quote occurs verbatim (whitespace-normalised) on the stated page,
- its category / support area keyword occurs in the quote itself,
- free text copied from the document (timing, responsibility) passes the
  medical-term filter.
Summaries are never taken from the document or the model: they are fixed,
administrative templates per category, so no diagnosis can leak through them.
"""

from __future__ import annotations

import re

# Category → keyword that must appear in the quote (case-insensitive). Order = priority.
CATEGORY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [(c, re.compile(p, re.I)) for c, p in [
    ("rehabilitation", r"\breha|rehabilitation|anschlussheilverfahren|\bahv\b"),
    ("kur", r"\bkur(aufenthalt|heilverfahren)?\b"),
    ("pflegegeld", r"pflegegeld"),
    ("hauskrankenpflege", r"medizinische[nr]? hauskrankenpflege"),
    ("mobile_pflege", r"mobile[nr]? (haus)?krankenpflege|mobile[nr]? pflege|mobile dienste|heimhilfe|soziale dienste"),
    ("krankentransport", r"transport"),
    ("fahrtkosten", r"fahrt"),
    ("rezeptgebuehrenbefreiung", r"rezeptgebühr"),
    ("ernaehrungsberatung", r"ernährungsberat"),
    ("behandlungstermine", r"(behandlungs|bestrahlungs|therapie)termin"),
    ("hausarzt_kontrolle", r"(?=.*(hausärzt|hausarzt))(?=.*(kontrolle|termin))"),
    ("facharzt_kontrolle", r"(?=.*(ambulanz|fachärzt|facharzt))(?=.*(vorstellung|kontrolle|termin))"),
    ("heilbehelf_hilfsmittel", r"hilfsmittel|heilbehelf|rollator|gehhilfe|rollstuhl"),
    ("wohnraum_sicherheit", r"sturzgefahr"),
    ("psychosoziale_unterstuetzung", r"psychosozial|psychoonkolog|psychologische"),
    ("sozialberatung", r"sozialberatung|beratungs- und servicestelle|beratungsstelle"),
]]

SUPPORT_AREAS: list[tuple[str, re.Pattern[str]]] = [(a, re.compile(p, re.I)) for a, p in [
    ("koerperpflege", r"dusch|körperpflege|waschen|baden"),
    ("haushalt", r"haushalt"),
    ("einkauf", r"einkäuf|einkauf"),
    ("essen", r"essensversorgung|mahlzeit|\bessen\b"),
    ("mobilitaet", r"mobilität|gehstrecke|aufstehen"),
    ("medikamente", r"medikament"),
    ("organisation", r"organisator|antragstellung"),
    ("transport", r"transport|fahrten"),
]]

REHAB_FIELDS: list[tuple[str, re.Pattern[str]]] = [(f, re.compile(p, re.I)) for f, p in [
    ("onkologie", r"onkolog"), ("bewegungs_stuetzapparat", r"orthopäd|bewegungs|stützapparat"),
    ("neurologie", r"neurolog"), ("herz_kreislauf", r"kardiolog|herz-?kreislauf"),
    ("atemwege", r"pulmolog|atemweg|lungen"), ("psychiatrie", r"psychiatr"), ("rheumatologie", r"rheuma"),
    ("stoffwechsel", r"stoffwechsel"), ("haut", r"dermatolog"),
]]

SETTINGS = [("stationaer", re.compile(r"stationär", re.I)), ("ambulant", re.compile(r"ambulant", re.I)),
            ("zu_hause", re.compile(r"zu hause|häuslich|mobile", re.I))]

STATUS = [("zu_pruefen", re.compile(r"prüf|geprüft|klären|klärung|abklär", re.I)),
          ("organisiert", re.compile(r"organisiert", re.I)), ("geplant", re.compile(r"geplant", re.I)),
          ("empfohlen", re.compile(r"empf", re.I))]

TEMPLATES = {
    "rehabilitation": "{setting}Rehabilitation {status}.",
    "kur": "Kuraufenthalt {status}.",
    "pflegegeld": "Anspruch auf Pflegegeld {status}.",
    "hauskrankenpflege": "Medizinische Hauskrankenpflege organisieren.",
    "mobile_pflege": "Mobile Pflege bzw. soziale Dienste zu Hause organisieren.",
    "krankentransport": "Krankentransport zu Behandlungen {status}.",
    "fahrtkosten": "Unterstützung bei Fahrten bzw. Fahrtkosten zu Behandlungen klären.",
    "rezeptgebuehrenbefreiung": "Befreiung von der Rezeptgebühr {status}.",
    "ernaehrungsberatung": "Ernährungsberatung einbinden.",
    "behandlungstermine": "Behandlungstermine organisieren und koordinieren.",
    "hausarzt_kontrolle": "Termin zur hausärztlichen Kontrolle vereinbaren.",
    "facharzt_kontrolle": "Kontrolltermin in der Fachambulanz wahrnehmen.",
    "heilbehelf_hilfsmittel": "Hilfsmittel bzw. Heilbehelfe klären.",
    "wohnraum_sicherheit": "Wohnung auf Sturzgefahren überprüfen.",
    "psychosoziale_unterstuetzung": "Psychosoziale Unterstützung organisieren.",
    "sozialberatung": "Sozialberatung in Anspruch nehmen.",
    "sonstiges": "Weiteren Schritt mit der behandelnden Stelle klären.",
}
STATUS_TEXT = {"zu_pruefen": "soll geprüft werden", "empfohlen": "wird empfohlen", "geplant": "ist geplant",
               "organisiert": "ist organisiert"}
SETTING_TEXT = {"stationaer": "Stationäre ", "ambulant": "Ambulante ", "zu_hause": "", "unbestimmt": ""}
SUPPORT_TEXT = {
    "koerperpflege": "Unterstützung bei der Körperpflege.", "haushalt": "Unterstützung im Haushalt.",
    "einkauf": "Unterstützung beim Einkaufen.", "essen": "Unterstützung bei der Essensversorgung.",
    "mobilitaet": "Unterstützung bei der Mobilität.", "medikamente": "Unterstützung bei der Medikamenteneinnahme.",
    "organisation": "Unterstützung bei organisatorischen Aufgaben.", "transport": "Unterstützung beim Transport.",
    "sonstiges": "Unterstützung im Alltag.",
}

# Medical vocabulary that must never appear in text copied from a document.
_MEDICAL = re.compile(
    r"karzinom|tumor|krebs|onkolog|metasta|lymphknoten|diabet|hypertonie|blutdruck|demenz|fraktur|läsion|lipom|"
    r"skoliose|chemo|bestrahl|strahlen|therapie|diagnos|befund|fatigue|übelkeit|erbrechen|durchfall|infektion|"
    r"entzündung|schmerz|blutbild|elektrolyt|\bniere|kardio|neurolog|psychiatr|depress|operation|\bop\b|"
    r"sonograph|röntgen|mrt\b|ct\b|biops|v\.a\.|verdacht",
    re.I,
)
_ICD = re.compile(r"\b[A-TV-Z]\d{2}(\.\d{1,2})?\b")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("­", "")).strip()


def quote_on_page(quote: str, page_text: str) -> bool:
    q = norm(quote)
    return len(q) >= 4 and q in norm(page_text)


def category_of(text: str) -> str | None:
    for category, pattern in CATEGORY_PATTERNS:
        if pattern.search(text):
            return category
    return None


def category_supported(category: str, quote: str) -> bool:
    pattern = dict(CATEGORY_PATTERNS).get(category)
    return bool(pattern and pattern.search(quote))


def areas_of(text: str) -> list[str]:
    return [a for a, p in SUPPORT_AREAS if p.search(text)]


def rehab_field_of(quote: str) -> str | None:
    return next((f for f, p in REHAB_FIELDS if p.search(quote)), None)


def setting_of(quote: str) -> str:
    return next((s for s, p in SETTINGS if p.search(quote)), "unbestimmt")


# An explicit "not needed" is no recommendation: "Ernährungsberatung ist derzeit nicht erforderlich",
# "keine Reha notwendig", "nicht empfohlen", "entfällt".
_NEGATION = re.compile(
    r"\b(nicht|kein\w*)\b[^.;:]{0,40}?\b(erforderlich|notwendig|nötig|indiziert|empfohlen|vorgesehen|geplant|"
    r"möglich|sinnvoll|gewünscht)\b|\bentfällt\b|\bkein(e|en)? (bedarf|notwendigkeit|indikation)\b",
    re.I,
)
_AHV = re.compile(r"anschlussheilverfahren|\bahv\b", re.I)
_INTERVAL = re.compile(r"\b(?:in|nach|binnen|innerhalb von) (?:\d+|einer|einem|zwei|drei|vier|fünf|sechs|acht|zwölf)"
                       r"(?:\s*(?:-|–|bis)\s*\d+)? (?:Tag|Woche|Monat|Jahr)\w*", re.I)


def negated(quote: str, category: str | None = None) -> bool:
    """True if the statement says the category is not needed. Clauses are checked separately, so
    "Mobile Pflege wird empfohlen, eine Ernährungsberatung ist nicht erforderlich" keeps the first."""
    for clause in re.split(r"[,;]", quote):
        if _NEGATION.search(clause) and (category is None or category_of(clause) in (None, category)):
            return True
    return False


def interval_of(quote: str) -> str | None:
    """A written time span such as "in 6 Wochen", copied as is (never turned into a frequency)."""
    m = _INTERVAL.search(quote or "")
    return m.group(0) if m else None


def status_of(quote: str) -> str:
    return next((s for s, p in STATUS if p.search(quote)), "empfohlen")


class MedicalFilter:
    """Rejects copied text containing diagnosis vocabulary, ICD codes or substance names."""

    def __init__(self, substance_names: set[str] | None = None):
        self.substances = {s.casefold() for s in substance_names or set() if len(s) >= 5}

    def clean(self, text: str | None) -> bool:
        if not text:
            return True
        if _MEDICAL.search(text) or _ICD.search(text):
            return False
        words = {w.casefold() for w in re.findall(r"[A-Za-zÄÖÜäöüß]{5,}", text)}  # hyphen splits compounds
        return not (words & self.substances)


def summary_for(fact: dict, quote: str = "") -> str:
    if fact["type"] == "support_need":
        return SUPPORT_TEXT[fact.get("area", "sonstiges")]
    if fact["type"] == "vaccination_entry":
        return fact.get("summary", "Impfung")
    category = fact.get("category", "sonstiges")
    status = fact.get("status", "empfohlen")
    text = TEMPLATES[category].format(status=STATUS_TEXT[status], setting=SETTING_TEXT.get(fact.get("setting", ""), ""))
    if category == "rehabilitation" and _AHV.search(quote):
        text = text.replace("Rehabilitation", "Rehabilitation (Anschlussheilverfahren)", 1)
    if category in ("hausarzt_kontrolle", "facharzt_kontrolle") and (span := interval_of(quote)):
        text = f"{text[:-1]} ({span})."
    return text[0].upper() + text[1:]


def generalize_timing(timing: str | None, medical: MedicalFilter) -> str | None:
    if not timing:
        return None
    if medical.clean(timing):
        return timing[:120]
    if re.match(r"nach Abschluss", timing, re.I):
        return "nach Abschluss der laufenden Behandlung"
    return None
