"""Flattened tables whose columns are places: the quoted offer is never one place's offer.

The PDF extraction keeps the text of a table but not its cells. On „Übersicht über das Angebot der
Gesundheitszentren“ (ÖGK Serviceratgeber 2026, S. 90–91) the header row names seven centres
(„Angebot Landstraße Mariahilf … Graz Klagenfurt Linz“) and the rows list the specialties; the marks
that say which centre offers what are lost, only footnote stars („*“, „**“) remain. Such an excerpt
supports „the centres offer, among others, …“, never „in Graz there is …“. A quote from it therefore
gets a fixed server note, the explanation model is told so, and explanation sentences that tie a quoted
specialty to a single place are dropped – the model wording alone is not relied on.
"""
import re

from backend.appointment import PLACES, VIENNA

NOTE_LABEL = 'Tabelle ohne erhaltene Zuordnung'
_NAMES = sorted({*VIENNA, *(name for name, _ in PLACES)}, key=len, reverse=True)
_PLACE = re.compile(r'(?<!\w)(' + '|'.join(map(re.escape, _NAMES)) + r')(?!\w)')
# A header row: three or more places and at most two other words („Angebot“, „Leistung“), no sentence.
_HEADER_REST = re.compile(r'^[^\W\d_]+(?: [^\W\d_]+)?$')
# Words that tie a sentence to one place without naming it.
_DEICTIC = re.compile(r'\b(dort|dortige[nmrs]?|vor ort|hier|dieses zentrum|diesem zentrum|in ihrer nähe|'
                      r'in ihrer region|in ihrem ort|bei ihnen)\b', re.I)
# A sentence that speaks about all centres together or says to ask is what the note wants.
_TOGETHER = re.compile(r'insgesamt|welche[smr]? (zentrum|standort)|telefonisch', re.I)
_GENERIC = {'angebot', 'übersicht', 'gesundheitszentren', 'gesundheitszentrum', 'leistungen', 'werden', 'angeboten'}


def place_columns(excerpt: str) -> list[str]:
    """The place names of a flattened table's header row, or [] if the excerpt has no such table.

    The header must be followed by at least two more lines (the rows), so a sentence that lists
    places („in Wien, Linz, Klagenfurt und Graz“) is never a header.
    """
    lines = [line.strip() for line in excerpt.split('\n')]
    for i, line in enumerate(lines):
        places = list(dict.fromkeys(_PLACE.findall(line)))
        if len(places) < 3:
            continue
        rest = ' '.join(_PLACE.sub(' ', line).split())
        if (not rest or _HEADER_REST.match(rest)) and sum(1 for row in lines[i + 1:] if row) >= 2:
            return places
    return []


def _columns(quellen) -> dict[str, list[str]]:
    return {s.id: columns for s in quellen if (columns := place_columns(s.excerpt))}


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' und ' + names[-1]


def table_note(quellen, aussagen) -> str | None:
    """The fixed note when a verified claim quotes a flattened place table."""
    tables = _columns(quellen)
    used = [sid for sid in dict.fromkeys(c.quellen_id for c in aussagen) if sid in tables]
    if not used:
        return None
    places = list(dict.fromkeys(p for sid in used for p in tables[sid]))
    return (f'Hinweis ({NOTE_LABEL}): ' + ', '.join(f'[{sid}]' for sid in used)
            + ' stammt aus einer Übersichtstabelle, in der die Zuordnung der Angebote zu den einzelnen Standorten '
            f'nicht erhalten ist. Die Gesundheitszentren in {_join(places)} bieten insgesamt u. a. die zitierten '
            'Angebote an; welches Zentrum was anbietet, klären Sie bitte telefonisch mit dem Zentrum.')


def model_hint(excerpt: str) -> str | None:
    """Instruction attached to a flattened place table in the evidence for the model."""
    columns = place_columns(excerpt)
    if not columns:
        return None
    return (f'{NOTE_LABEL}: Die Spalten {", ".join(columns)} sind Standorte, aber welche Zeile zu welchem Standort '
            'gehört, ist verloren. Ordne kein Angebot daraus einem einzelnen Standort, dem Wohnort der Person '
            'oder „dort“ zu; nur „die Gesundheitszentren bieten insgesamt u. a. … an“.')


def _terms(aussagen, tables) -> list[str]:
    """Specialty words of the quotes from flattened tables („Kinderheilkunde“, „Logopädie“)."""
    terms = []
    for claim in aussagen:
        if claim.quellen_id not in tables:
            continue
        for word in claim.beleg.split():
            word = word.strip('*,;:.()')
            if (len(word) >= 5 and not word.endswith('-') and word[0].isupper()
                    and word.casefold() not in _GENERIC and not _PLACE.fullmatch(word)):
                terms.append(word)
    return list(dict.fromkeys(terms))


def without_place_claims(text: str, quellen, aussagen) -> str:
    """Drop explanation sentences that tie a specialty of a flattened table to one place.

    One place means: exactly one place name, or a word like „dort“ – unless the sentence speaks
    about the centres together („insgesamt“, „welches Zentrum“, „telefonisch“).
    """
    tables = _columns(quellen)
    terms = _terms(aussagen, tables)
    if not terms or not text.strip():
        return text
    term = re.compile(r'(?<!\w)(' + '|'.join(map(re.escape, terms)) + r')(?!\w)', re.I)
    lines = []
    for line in text.split('\n'):
        if not line.strip():
            lines.append('')
            continue
        kept = []
        # Source marks after the full stop („… vorgesehen. [Q2] [Q1]“) belong to the sentence before.
        for sentence in re.split(r'(?<=[.!?…])\s+(?!\[Q\d)', line.strip()):
            places = set(_PLACE.findall(sentence))
            local = len(places) == 1 or (not places and _DEICTIC.search(sentence))
            if term.search(sentence) and local and not _TOGETHER.search(sentence):
                continue
            kept.append(sentence)
        if kept:
            lines.append(line[:len(line) - len(line.lstrip())] + ' '.join(kept))
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def with_table_note(text: str, note: str | None) -> str:
    """Append the fixed note to a non-empty explanation unless it is already there."""
    if not note or not text.strip() or note in text:
        return text
    return text.rstrip() + '\n\n' + note
