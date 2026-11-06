"""Answer style for the demo chat: detail depth, plain language and who the case is about.

Detail depth and plain language are detected deterministically from the person's own
messages, so a wish like "Antworte immer kurz" survives every later turn of the session
even without an account memory. A one-off wish ("jetzt ganz kurz") applies only to its
own message. The planner's guess is used only where the wording says nothing.
"""
import re

DETAIL_LEVELS = ('kurz', 'normal', 'ausfuehrlich')
# How many verified claims each depth may publish (validated in assistant.answer).
MAX_CLAIMS = {'kurz': 2, 'normal': 3, 'ausfuehrlich': 5}

MEMORY_SHORT = 'Antwortstil: kurz'
MEMORY_DETAILED = 'Antwortstil: ausführlich'
MEMORY_SIMPLE = 'Antwortstil: leichte Sprache'

# "kurz" only counts next to answer words: "Ich war kurz im Spital" is no style wish.
_SHORT = re.compile(r'\b(ganz|sehr|möglichst|nur|bitte)\s+kurz\b|\bkurz\s+(bitte|und bündig|erklär\w*|antwort\w*|'
                    r'zusammengefasst|gefasst|gesagt|halten)\b|\b(antworte\w*|antwort|erklär\w*|fass\w*)\b[^.?!]{0,30}'
                    r'\bkurz\b|\bkürzer\b|\bin (einem|ein|zwei) (satz|sätzen)\b', re.I)
_DETAILED = re.compile(r'\b(ganz |sehr |möglichst )*(ausführlich|genau(er)? erklär|im detail|detailliert|'
                       r'ausführlicher|mehr details)\w*', re.I)
_SIMPLE = re.compile(r'\b(einfache[rn]?|leichte[rn]?) sprache\b|\beinfach(er)? (erklär|sagen|formulier)|'
                     r'\bin einfachen worten\b', re.I)
_ALWAYS = re.compile(r'\b(immer|ab jetzt|von nun an|ab sofort|grundsätzlich|bitte stets|stets|künftig|in zukunft)\b',
                     re.I)
_LENGTH_WORD = re.compile(r'kurz|knapp|ausführlich|lang|\bnormal\b', re.I)
_LANGUAGE_WORD = re.compile(r'sprache|einfach', re.I)
_STOP = re.compile(r'\b(nicht mehr|nicht so|wieder normal|normal antworten|normale sprache)\b', re.I)

# The relative is inserted into a prompt, so only a short plain noun phrase is accepted.
_PERSON = re.compile(r'^[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß \-]{1,38}$')
_SELF = re.compile(r'^(ich|ich selbst|selbst|mich|mir|die person selbst|keine|niemand|-)$', re.I)


def clean_person(value) -> str:
    text = ' '.join(str(value).split()) if isinstance(value, str) else ''
    if not text or _SELF.match(text) or not _PERSON.match(text) or len(text.split()) > 4:
        return ''
    return text


_SENTENCE = re.compile(r'[.!?;\n]+')


def _sentence_style(text: str) -> tuple[str | None, bool | None, bool]:
    detail = 'ausfuehrlich' if _DETAILED.search(text) else 'kurz' if _SHORT.search(text) else None
    simple = True if _SIMPLE.search(text) else None
    # "Bitte nicht mehr so kurz", "wieder normale Sprache" – but not "kommt nicht mehr zurecht".
    if _STOP.search(text) and (_LENGTH_WORD.search(text) or _LANGUAGE_WORD.search(text)):
        about_language = simple is not None or bool(_LANGUAGE_WORD.search(text))
        about_length = detail is not None or bool(_LENGTH_WORD.search(text)) or not about_language
        return ('normal' if about_length else None), (False if about_language else None), True
    return detail, simple, bool(_ALWAYS.search(text))


def _wishes(message: str):
    """Style wishes per sentence: "immer" only makes its own sentence lasting."""
    return [_sentence_style(part) for part in _SENTENCE.split(message or '') if part.strip()]


def _merge(wishes, detail=None, simple=None):
    for d, s, _ in wishes:
        detail = d if d is not None else detail
        simple = s if s is not None else simple
    return detail, simple


def message_style(message: str) -> tuple[str | None, bool | None, bool]:
    """(detail or None, plain language or None, some wish applies to later turns too)."""
    wishes = _wishes(message)
    return (*_merge(wishes), any(lasting for *_, lasting in wishes))


def session_style(history, message: str, memories=(), planned_detail='normal', planned_simple=False):
    """Detail depth and plain language for this turn.

    Order: explicit wish in this message > lasting wish from this session > account
    memory > planner guess > normal.
    """
    texts = {m.get('text', '') for m in memories}
    detail = 'kurz' if MEMORY_SHORT in texts else 'ausfuehrlich' if MEMORY_DETAILED in texts else None
    simple = True if MEMORY_SIMPLE in texts else None
    for turn in history or ():
        detail, simple = _merge([w for w in _wishes(turn.get('frage', '')) if w[2]], detail, simple)
    d, s = _merge(_wishes(message))
    detail = d or detail or (planned_detail if planned_detail in DETAIL_LEVELS else 'normal')
    simple = s if s is not None else simple if simple is not None else bool(planned_simple)
    return detail, simple


def lasting_memory(message: str) -> list[str]:
    """Memory facts for an explicit lasting wish, so it also holds in later chats."""
    detail, simple = _merge([w for w in _wishes(message) if w[2]])
    facts = []
    if detail == 'kurz':
        facts.append(MEMORY_SHORT)
    elif detail == 'ausfuehrlich':
        facts.append(MEMORY_DETAILED)
    if simple:
        facts.append(MEMORY_SIMPLE)
    return facts


def answer_depth(detail: str) -> str:
    """Instruction for the verified-claims call (assistant.answer)."""
    return {'kurz': 'Antworte sehr knapp auf Deutsch, höchstens zwei Aussagen, nur zum Kern der Frage. ',
            'ausfuehrlich': 'Antworte ausführlich auf Deutsch mit drei bis fünf Aussagen. Decke, soweit belegt, '
                            'ab: was es ist, wer zahlt, wie man es beantragt und was danach geschieht. '
            }.get(detail, 'Antworte kurz und verständlich auf Deutsch, höchstens drei Aussagen. ')


def explanation_depth(detail: str) -> str:
    """Instruction for the streamed explanation (streaming.stream_explanation)."""
    return {'kurz': 'Antworte sehr kurz: höchstens zwei kurze Sätze, nur der wichtigste nächste Schritt, '
                    'keine Nebenaspekte. ',
            'ausfuehrlich': 'Erkläre ausführlich in mehreren kurzen Absätzen (etwa sechs bis zehn Sätze): was es '
                            'ist, wer zahlt, wie man es beantragt und was danach geschieht, soweit die Zitate das '
                            'tragen. Erfinde für fehlende Punkte nichts und erwähne sie nicht. '
            }.get(detail, 'Erkläre in wenigen kurzen Sätzen, welche belegten Möglichkeiten oder nächsten Schritte '
                          'zur Frage passen. ')


PLAIN_LANGUAGE = ('Schreibe in Leichter Sprache: höchstens 12 Wörter pro Satz, ein Gedanke pro Satz, keine '
                  'Nebensätze, kein Passiv, keine Abkürzungen. Erkläre jedes Fachwort sofort im nächsten Satz '
                  '(zum Beispiel: „Der Träger ist die Stelle, die das Geld zahlt.“). ')


def addressee(person: str) -> str:
    """Speak to the asking relative, describe the affected person in the third person."""
    if not person:
        return ''
    return (f'Die Frage betrifft nicht die schreibende Person selbst, sondern: {person}. Sprich die schreibende '
            f'Person mit „Sie“ an, beschreibe aber Lage, Voraussetzungen, Versicherung, Wohnort, Behandlung und '
            f'Anträge in der dritten Person dieser betroffenen Person (etwa „Ihre Mutter“, „Ihr Vater“, „sie“, '
            f'„er“). Zitate in der Sie-Form meinen dann die betroffene Person; formuliere sie entsprechend um. ')
