"""Statutory base amounts are not today's payout.

§ 5 BPGG lists the Pflegegeld *Grundbeträge*. The current amounts are set every year
by regulation and are not in the knowledge base (see the `unknowns` of the Pflegegeld
catalogue entry). A quoted base amount therefore always gets a fixed server note; the
model wording alone is not relied on.
"""
import re

# (law_id, section) whose amounts are statutory base amounts, not current amounts.
BASE_AMOUNT_SECTIONS = {('BPGG', '5')}
_CITATION = re.compile(r'§\s*5\b(?![a-z]).*\bBPGG\b', re.I)
AMOUNT = re.compile(r'\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\s*(?:Euro|EUR|€)', re.I)

BASE_AMOUNT_NOTE = (
    'Wichtig: Die genannten Beträge sind die gesetzlichen Grundbeträge nach § 5 BPGG, nicht die heute '
    'ausbezahlten Beträge. Die aktuellen Pflegegeldbeträge werden jährlich per Verordnung festgestellt und '
    'sind in meinen Quellen nicht enthalten. Den aktuellen Betrag erfahren Sie bei der für Ihr Pflegegeld '
    'zuständigen Stelle, etwa der Pensionsversicherungsanstalt.')


def base_amount_source(source) -> bool:
    data = source if isinstance(source, dict) else source.model_dump()
    read = data.get('read') or {}
    args = read.get('args') or {}
    if read.get('tool') == 'read_law_section' and (
            str(args.get('law_id', '')).upper(), str(args.get('number', '')).strip()) in BASE_AMOUNT_SECTIONS:
        return True
    return bool(_CITATION.search(data.get('citation') or ''))


def base_amount_note(quellen, aussagen) -> str | None:
    """The fixed note when a verified claim quotes an amount from a base-amount provision."""
    base = {s.id for s in quellen if base_amount_source(s)}
    if any(c.quellen_id in base and AMOUNT.search(c.beleg) for c in aussagen):
        return BASE_AMOUNT_NOTE
    return None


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
