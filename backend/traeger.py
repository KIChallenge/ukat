"""Which social-insurance carrier the person belongs to, and whether a cited rule is another carrier's.

Much of the public knowledge base is written for the ÖGK (Serviceratgeber, Satzung, Wien forms,
catalogue entries such as fahrtkostenzuschuss). An SVS or BVAEB insured person must not be told
„die ÖGK ersetzt …" as if it were their rule. The carrier comes only from what the person said
(message, earlier messages, memory); it is never guessed from sources or model output.

Health insurer and pension insurer are different roles: a PVA pension says only that the person is
*usually* ÖGK health-insured, and never which carrier is responsible for a particular benefit
(Reha, Pflegegeld, Fahrtkosten each follow their own rules). Responsibility is stated only where a
quote says so; otherwise the explanation keeps it open („in der Regel …, bitte nachfragen“).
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
# responsibilities (Reha, Pflegegeld) belong to SVS/BVAEB for their own insured persons. A PVA rule is
# never foreign for an ÖGK insured person or anyone who named a PVA pension (see Carrier.pension).
_FOREIGN = {'oegk': {'svs', 'bvaeb'}, 'svs': {'oegk', 'bvaeb', 'pva'}, 'bvaeb': {'oegk', 'svs', 'pva'}}


@dataclass(frozen=True)
class Carrier:
    id: str           # oegk | svs | bvaeb (health insurer, matches the search_knowledge insurer filter)
    explicit: bool    # named by the person; False = inferred from occupation or pension
    pension: str | None = None   # pension insurer the person named (pva), a separate role


def _matches(pattern, text):
    for m in pattern.finditer(text):
        if not _NEGATED.search(text[max(0, m.start() - 40):m.start()]):
            yield m


def _carrier_in(text):
    """Last carrier the text attributes to the person, or None if none or contradictory."""
    if not isinstance(text, str) or not text.strip():
        return None
    found = []
    pension = None
    for cid, pattern in _MENTIONS.items():
        found += [(m.start(), cid, True) for m in _matches(pattern, text)]
    for m in _matches(_PVA_PENSION, text):
        # An ASVG pension from the PVA usually comes with ÖGK health insurance (not certain).
        found = [f for f in found if not (f[1] == 'pva' and m.start() <= f[0] < m.end())]
        found.append((m.start(), 'oegk', False))
        pension = 'pva'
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
        return Carrier(cid, True, pension)
    implied = {f[1] for f in found}
    return Carrier(implied.pop(), False, pension) if len(implied) == 1 else None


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
            # The person's own pension insurer is not foreign, whatever the health insurer.
            named &= _FOREIGN[carrier.id] - {carrier.pension}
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
    if carrier.explicit:
        who = f'Sie sind laut Ihren Angaben bei der {own} versichert'
    elif carrier.pension:
        who = (f'Sie beziehen laut Ihren Angaben eine Pension der {NAMES[carrier.pension]}; krankenversichert '
               f'sind Sie damit in der Regel bei der {own}')
    else:
        who = f'Nach Ihren Angaben sind Sie in der Regel bei der {own} versichert'
    # Which carrier handles a benefit depends on the benefit: never a flat „zuständig ist …“.
    return (f'{rule} {who}. Diese Regel ist für Sie nicht maßgeblich; Ansprechstelle ist in der Regel die {own}, '
            f'ihre Regeln und Beträge können abweichen. Bitte klären Sie Zuständigkeit, Voraussetzungen und Antrag '
            f'direkt bei der {own}.')


# Quotes with exclusions or person groups („ausgenommen …“, „für die nach § … Anspruchsberechtigten“) are
# rules for some persons; the explanation must not turn them into „Für Sie gilt …“ (c12: Bundesbeamtin).
_CONDITIONAL = ('Wende eine Regel nie mit „Für Sie gilt“, „Sie bekommen“ oder „Ihnen steht zu“ auf die Person an, '
                'wenn das Zitat Ausnahmen, bestimmte Personengruppen oder Voraussetzungen nennt (etwa „ausgenommen …“, '
                '„für Anspruchsberechtigte nach § …“), von denen die Person nicht ausdrücklich gesagt hat, dass sie '
                'sie erfüllt: Gib die Regel dann mit ihrer Ausnahme als Regel des Trägers wieder („Die BVAEB leistet '
                '… für Anspruchsberechtigte, ausgenommen …“) und sage, dass der Träger klärt, ob sie auf die Person '
                'zutrifft. ')


def explanation_note(answer, carrier):
    """Demo chat: instruction to say in the explanation that a cited rule is another carrier's; '' if not needed.

    Replaces the fixed carrier_note there: the Lotse says it in its own words, once, instead of a separate box.
    """
    foreign = foreign_carriers(answer, carrier)
    if not foreign:
        return ''
    rule = f'Die ausgewählten Zitate enthalten eine Regel von {_join(foreign)}. '
    say = ('Beruht die Antwort auf dieser Regel, sage das genau einmal in einem kurzen, freundlichen Satz im letzten '
           'Absatz, ohne Überschrift und ohne Warnton: ')
    if carrier is None:
        others = ('bei der SVS, der BVAEB oder einer Krankenfürsorgeanstalt' if foreign == ['oegk']
                  else 'bei einem anderen Träger')
        return (rule + 'Der Träger der Person ist unbekannt. ' + say + f'Die Regel gilt für Versicherte '
                f'{_join(foreign)}; wer {others} versichert ist, fragt dort nach, weil die Regeln abweichen können. '
                'Nenne den Träger dabei mit Namen. ')
    own = NAMES[carrier.id]
    return (rule + say + f'Diese Regel ist für die Person nicht maßgeblich; Zuständigkeit, Voraussetzungen und Antrag '
            f'klärt sie in der Regel direkt bei der {own}. ')


def explanation_rule(carrier):
    """Instruction for the explanation stream about carriers, roles and responsibility."""
    if carrier is None:
        return ('Nennt ein Zitat einen bestimmten Versicherungsträger (etwa die ÖGK), stelle ihn nicht als '
                'Träger der Person dar: Der Träger der Person ist unbekannt. Schreibe dann, dass die Regel '
                'für Versicherte dieses Trägers gilt. ' + _CONDITIONAL)
    own = NAMES[carrier.id]
    if carrier.explicit:
        facts = f'Die Person ist laut eigenen Angaben bei der {own} versichert. '
    elif carrier.pension:
        pension = NAMES[carrier.pension]
        facts = (f'Die Person bezieht laut eigenen Angaben eine Pension der {pension}. Die {pension} ist ihr '
                 f'Pensionsversicherungsträger, nicht ihre Krankenversicherung; krankenversichert ist sie damit nur '
                 f'in der Regel bei der {own} (nicht gesichert, schreibe „in der Regel“, nie „als ÖGK-Versicherte“). ')
    else:
        facts = f'Die Person ist vermutlich bei der {own} versichert (nicht gesichert, schreibe „in der Regel“). '
    foreign = sorted(_FOREIGN[carrier.id] - {carrier.pension}, key=list(NAMES).index)
    return (facts +
            'Welcher Träger für eine Leistung zuständig ist, hängt von der Leistung und der Lage der Person ab '
            '(etwa Rehabilitation, Pflegegeld oder Fahrtkosten können bei verschiedenen Trägern liegen). Schreibe '
            'nie pauschal „für Sie ist … zuständig“. Nenne einen Träger nur dann als für diese Leistung zuständig, '
            'wenn ein Zitat das für die Lage der Person ausdrücklich sagt; sonst schreibe „in der Regel …“ und '
            'empfiehl, die Zuständigkeit bei dem Träger nachzufragen. '
            f'Stammt ein Zitat von {" oder ".join("der " + NAMES[c] for c in foreign)}, stelle es als Regel dieses Trägers dar, nicht als Regel '
            f'der Person, und schreibe nie, dass dieser Träger ihr etwas ersetzt oder ihren Antrag bewilligt. '
            + _CONDITIONAL)
