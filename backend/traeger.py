"""Which social-insurance carrier the person belongs to, and whether a cited rule is another carrier's.

Much of the public knowledge base is written for the ÖGK (Serviceratgeber, Satzung, Wien forms,
catalogue entries such as fahrtkostenzuschuss). An SVS or BVAEB insured person must not be told
„die ÖGK ersetzt …" as if it were their rule. The carrier comes only from what the person said
(message, earlier messages, memory); it is never guessed from sources or model output.
"""
from dataclasses import dataclass
import re

NAMES = {'oegk': 'ÖGK', 'svs': 'SVS', 'bvaeb': 'BVAEB', 'pva': 'PVA'}

# Explicit carrier names, as they appear in user text and in quotes/citations.
_MENTIONS = {
    'oegk': re.compile(r'\b(?:ÖGK|OEGK)\b|österreichische[nr]? gesundheitskasse', re.I),
    'svs': re.compile(r'\bSVS\b|sozialversicherungsanstalt der selbst(?:st)?ändigen', re.I),
    'bvaeb': re.compile(r'\bBVAEB\b|versicherungsanstalt öffentlich bediensteter', re.I),
    'pva': re.compile(r'\bPVA\b|pensionsversicherungsanstalt', re.I),
}
# What a person says about themselves that implies the health-insurance carrier.
_PVA_PENSION = re.compile(r'pension\w* (?:von|bei|aus) der (?:PVA|pensionsversicherungsanstalt)|\bPVA-pension', re.I)
_IMPLIED = {
    'svs': re.compile(r'\bselbst(?:st)?ändig|\bgewerbetreibend|\blandwirt(?:in)?\b|\bbäuerin\b|'
                      r'\bneue[rn]? selbst(?:st)?ändige', re.I),
    'bvaeb': re.compile(r'\bbeamt(?:in|innen|er|e|en)?\b|\beisenbahner(?:in)?\b', re.I),
}
_NEGATED = re.compile(r'(?:\bnicht|\bnie|\bkein\w*|\bfrüher|\bnicht mehr)\b[^.,;!?]{0,25}$', re.I)

# Health insurers whose rules can differ from each other; the PVA is a pension insurer whose
# responsibilities (Reha, Pflegegeld) belong to SVS/BVAEB for their own insured persons.
_FOREIGN = {'oegk': {'svs', 'bvaeb'}, 'svs': {'oegk', 'bvaeb', 'pva'}, 'bvaeb': {'oegk', 'svs', 'pva'}}


@dataclass(frozen=True)
class Carrier:
    id: str           # oegk | svs | bvaeb (health insurer, matches the search_knowledge insurer filter)
    explicit: bool    # named by the person; False = inferred from occupation or pension


def _matches(pattern, text):
    for m in pattern.finditer(text):
        if not _NEGATED.search(text[max(0, m.start() - 40):m.start()]):
            yield m


def _carrier_in(text):
    """Last carrier the text attributes to the person, or None if none or contradictory."""
    if not isinstance(text, str) or not text.strip():
        return None
    found = []
    for cid, pattern in _MENTIONS.items():
        found += [(m.start(), cid, True) for m in _matches(pattern, text)]
    for m in _matches(_PVA_PENSION, text):
        # An ASVG pension from the PVA comes with ÖGK health insurance.
        found = [f for f in found if not (f[1] == 'pva' and m.start() <= f[0] < m.end())]
        found.append((m.start(), 'oegk', False))
    for cid, pattern in _IMPLIED.items():
        found += [(m.start(), cid, False) for m in _matches(pattern, text)]
    # The PVA alone is a pension insurer, not a health insurer: no statement about the carrier.
    found = [f for f in found if f[1] != 'pva']
    if not found:
        return None
    named = {f[1] for f in found if f[2]}
    if len(named) > 1:
        return None   # „ÖGK oder SVS?" – the person did not say which one is theirs
    if named:
        cid = named.pop()
        return Carrier(cid, True)
    implied = {f[1] for f in found}
    return Carrier(implied.pop(), False) if len(implied) == 1 else None


def person_carrier(message, history=(), memories=()):
    """Current message first, then the latest earlier message, then the remembered facts."""
    for text in [message, *reversed(list(history)), *reversed(list(memories))]:
        carrier = _carrier_in(text)
        if carrier is not None:
            return carrier
    return None


def carriers_named(text):
    return {cid for cid, pattern in _MENTIONS.items() if isinstance(text, str) and pattern.search(text)}


def foreign_carriers(answer, carrier):
    """Carriers other than the person's that the verified quotes (or their sources) speak for.

    Known carrier: quote, source title and citation count („§ 46 Satzung ÖGK", „ÖGK Serviceratgeber").
    Unknown carrier: only a carrier named in the quote itself, so general ÖGK-guide answers stay quiet.
    A quote that also names the person's own carrier is theirs and is not flagged.
    """
    if answer.status != 'belegt':
        return []
    sources = {s.id: s for s in answer.quellen}
    flagged = []
    for claim in answer.aussagen:
        source = sources.get(claim.quellen_id)
        named = carriers_named(claim.beleg)
        if carrier is not None and source is not None:
            named |= carriers_named(source.title) | carriers_named(source.citation)
        if carrier is None:
            named &= {'oegk', 'svs', 'bvaeb'}
        elif carrier.id in named:
            continue
        else:
            named &= _FOREIGN[carrier.id]
        flagged += [c for c in ('oegk', 'svs', 'bvaeb', 'pva') if c in named and c not in flagged]
    return flagged


def _join(ids):
    names = ['der ' + NAMES[c] for c in ids]
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' und ' + names[-1]


def carrier_note(answer, carrier):
    """Fixed, non-model note when the cited rule belongs to another carrier; None if not needed."""
    foreign = foreign_carriers(answer, carrier)
    if not foreign:
        return None
    rule = f'Die zitierte Regel stammt von {_join(foreign)}.'
    if carrier is None:
        if foreign == ['oegk']:
            return (rule + ' Sie gilt für ÖGK-Versicherte. Sind Sie bei der SVS, der BVAEB oder einer '
                    'Krankenfürsorgeanstalt versichert, ist diese zuständig und kann andere Regeln haben – '
                    'bitte dort nachfragen.')
        return (rule + ' Sie gilt nur für Versicherte dieses Trägers. Zuständig ist Ihr eigener '
                'Versicherungsträger; seine Regeln können abweichen.')
    own = NAMES[carrier.id]
    who = (f'Sie sind laut Ihren Angaben bei der {own} versichert' if carrier.explicit else
           f'Nach Ihren Angaben sind Sie in der Regel bei der {own} versichert')
    return (f'{rule} {who}: Zuständig ist die {own}, ihre Regeln und Beträge können abweichen. '
            f'Bitte klären Sie Voraussetzungen und Antrag direkt bei der {own}.')


def explanation_rule(carrier):
    """Instruction for the explanation stream; empty when the carrier is unknown."""
    if carrier is None:
        return ('Nennt ein Zitat einen bestimmten Versicherungsträger (etwa die ÖGK), stelle ihn nicht als '
                'Träger der Person dar: Der Träger der Person ist unbekannt. Schreibe dann, dass die Regel '
                'für Versicherte dieses Trägers gilt. ')
    own = NAMES[carrier.id]
    return (f'Die Person ist {"" if carrier.explicit else "vermutlich "}bei der {own} versichert. Stammt ein Zitat '
            f'von einem anderen Träger (etwa ÖGK oder PVA), schreibe nie, dass dieser Träger für die Person '
            f'zuständig ist, ihr etwas ersetzt oder ihren Antrag bewilligt. Stelle es ausdrücklich als Regel '
            f'dieses anderen Trägers dar und sage, dass für die Person die {own} zuständig ist und andere '
            f'Regeln haben kann. ')
