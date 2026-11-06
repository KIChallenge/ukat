"""Statutory base amounts are not today's payout.

§ 5 BPGG lists the Pflegegeld *Grundbeträge*. The current amounts are set every year
by regulation and are not in the knowledge base (see the `unknowns` of the Pflegegeld
catalogue entry). Other law sections state an amount and, in the same section, that it is
replaced every year (e.g. § 162 Abs. 3b ASVG: „An die Stelle des … Betrages tritt ab 1. Jänner
eines jeden Jahres der … mit dem jeweiligen Anpassungsfaktor … vervielfachte Betrag.“).
A quoted amount from such a provision therefore always gets a fixed server note; the
model wording alone is not relied on. No current amount is ever stated by the server.
"""
import re

# (law_id, section) whose amounts are statutory base amounts, not current amounts.
# § 5 BPGG: Pflegegeld-Grundbeträge; § 162 ASVG: Wochengeld-Fixbetrag (Abs. 3b);
# § 293 ASVG: Ausgleichszulagen-Richtsätze. All are adjusted every year.
PFLEGEGELD_SECTIONS = {('BPGG', '5')}
BASE_AMOUNT_SECTIONS = PFLEGEGELD_SECTIONS | {('ASVG', '162'), ('ASVG', '293')}
_PFLEGEGELD_CITATION = re.compile(r'§\s*5\b(?![a-z]).*\bBPGG\b', re.I)
_CITATION = re.compile(r'§\s*(?:162|293)\b(?![a-z]).*\bASVG\b', re.I)
AMOUNT = re.compile(r'\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\s*(?:Euro|EUR|€)', re.I)
# Wording in a law text that says an amount is replaced or adjusted over time.
ADJUSTED = re.compile(
    r'aufwertungszahl|anpassungsfaktor|vervielfacht|valorisier|richts[aä]tz'
    r'|ab\s+1\.\s*jänner\s+(?:eines\s+)?jed\w*\s+(?:kalender)?jahres'
    r'|jährlich\w*\s+(?:\S+\s+){0,6}?(?:angepasst|aufgewertet|neu\s+festgesetzt|festgestellt)', re.I)
# Characters around a quote in which an adjustment rule counts as the same provision.
NEARBY = 900

BASE_AMOUNT_NOTE = (
    'Wichtig: Die genannten Beträge sind die gesetzlichen Grundbeträge nach § 5 BPGG, nicht die heute '
    'ausbezahlten Beträge. Die aktuellen Pflegegeldbeträge werden jährlich per Verordnung festgestellt und '
    'sind in meinen Quellen nicht enthalten. Den aktuellen Betrag erfahren Sie bei der für Ihr Pflegegeld '
    'zuständigen Stelle, etwa der Pensionsversicherungsanstalt.')
ADJUSTED_AMOUNT_NOTE = (
    'Wichtig: Der zitierte Betrag aus {citation} ist ein gesetzlicher Grundbetrag. Laut Gesetz wird er '
    'regelmäßig angepasst (etwa jährlich mit einem Anpassungsfaktor oder einer Aufwertungszahl); der heute '
    'geltende Betrag kann davon abweichen. Den aktuellen Betrag erfahren Sie beim zuständigen '
    'Sozialversicherungsträger.')


def _data(source) -> dict:
    return source if isinstance(source, dict) else source.model_dump()


def _section(data: dict) -> tuple[str, str] | None:
    read = data.get('read') or {}
    if read.get('tool') != 'read_law_section':
        return None
    args = read.get('args') or {}
    return str(args.get('law_id', '')).upper(), str(args.get('number', '')).strip()


def pflegegeld_source(source) -> bool:
    data = _data(source)
    return _section(data) in PFLEGEGELD_SECTIONS or bool(_PFLEGEGELD_CITATION.search(data.get('citation') or ''))


def base_amount_source(source) -> bool:
    """A section on the explicit list of base-amount provisions."""
    data = _data(source)
    return (pflegegeld_source(data) or _section(data) in BASE_AMOUNT_SECTIONS
            or bool(_CITATION.search(data.get('citation') or '')))


def _flat(text: str) -> str:
    return ' '.join(text.split())


def adjusted_amount(source, quote: str) -> bool:
    """The quote names an amount and its law text says that amount is adjusted over time.

    Explicitly listed sections always count. Otherwise only law sections count, and only an
    adjustment rule within NEARBY characters of the quote (same provision, adjacent sentences);
    a guide or catalogue states its own amounts for its validity date.
    """
    if not AMOUNT.search(quote):
        return False
    data = _data(source)
    if base_amount_source(data):
        return True
    if _section(data) is None:
        return False
    excerpt, needle = _flat(data.get('excerpt') or ''), _flat(quote)
    at = excerpt.find(needle)
    if at < 0:
        return False
    return bool(ADJUSTED.search(excerpt[max(0, at - NEARBY):at + len(needle) + NEARBY]))


def base_amount_note(quellen, aussagen) -> str | None:
    """The fixed note when a verified claim quotes an amount from a base-amount provision."""
    sources = {s.id: s for s in quellen}
    notes = []
    for claim in aussagen:
        source = sources.get(claim.quellen_id)
        if source is None or not adjusted_amount(source, claim.beleg):
            continue
        note = BASE_AMOUNT_NOTE if pflegegeld_source(source) else ADJUSTED_AMOUNT_NOTE.format(
            citation=source.citation or 'dem Gesetz')
        if note not in notes:
            notes.append(note)
    return '\n\n'.join(notes) or None


def with_base_amount_note(text: str, note: str | None) -> str:
    """Append the fixed note unless the paraphrase already says all of it.

    Already said means: it names the Grundbetrag, the current amount and the responsible office.
    Anything less (or another language) gets the fixed German note.
    """
    if not note or not text.strip() or note in text:
        return text
    if all(re.search(word, text, re.I) for word in (r'grundbetr', r'aktuelle?n?\b', r'zuständig')):
        return text
    return text.rstrip() + '\n\n' + note
