"""Prevention: one voluntary question about illnesses in the family (use case §3.4).

Only in a prevention context (Vorsorgeuntersuchung, Früherkennung, Impfungen, Gesundheitscheck)
may the Lotse ask once, with a fixed wording and fixed answer options in the person's language,
whether illnesses such as bowel or breast cancer, heart and circulatory diseases or diabetes occur
in the family. The answer only steers the search for sourced prevention offers and their
explanation. It is health data about relatives: it never goes into the memory, the step plan,
follow-ups, statistics or logs, only into the chat history of this session like any message.
Questions about the person's own diagnoses or symptoms stay forbidden everywhere.
"""
import re

from backend.language import BKS, LANGUAGES

# Prevention context: current message or the planner's (always German) search question.
PREVENTION = re.compile(
    r'vorsorge|fr(ü|ue)herkenn|gesundheits-?check|gesundenuntersuchung|impf|screening|mammogra|koloskop|'
    r'darmspiegel|krebsabstrich|pr(ä|ae)vention|'
    r'check-?up|prevent|vaccin|immuni[sz]|önleyici|tarama|aşı|prevenc|preventiv|vakcin|cijep|'
    r'профілакт|скринінг|щеплен|вакцин|وقائ|وقاية|تطعيم|لقاح', re.I)

FAMILY = re.compile(
    r'famil|eltern|geschwister|verwandt|vater|mutter|bruder|schwester|oma\b|opa\b|gro(ß|ss)(mutter|vater|eltern)|'
    r'parent|sibling|relative|mother|father|brother|sister|grand|'
    r'\baile|ebeveyn|anne\b|baba\b|kardeş|akraba|'
    r'porodic|obitelj|roditelj|braća|brać|sestr|rodbin|otac|majk|'
    r'сім.?[ея]|родин|батьк|мати|матір|брат|сестр|'
    r'عائل|أسر|والد|أقارب|إخوة|أخوات', re.I)

ILLNESS = re.compile(
    r'erkrank|krankheit|krebs|karzinom|tumor|diabetes|zucker|herz|kreislauf|schlaganfall|infarkt|vorbelast|'
    r'vorgeschicht|anamnese|'
    r'illness|disease|(medical|health) conditions?|conditions? (such as|like)|cancer|diabet|heart|stroke|'
    r'hastal|kanser|diyabet|kalp|'
    r'bolest|oboljen|\brak\b|dijabet|srčan|srcan|'
    r'хвор|захвор|\bрак|діабет|серц|'
    r'مرض|أمراض|سرطان|سكري|قلب', re.I)

# In a prevention context a clarification about the person's own health is never allowed.
OWN_HEALTH = re.compile(
    r'vorerkrank|(haben|hatten|leiden) sie\b.{0,40}(erkrank|krankheit|krebs|diabetes|beschwerden)|'
    r'sind sie (selbst )?(erkrankt|krank)\b|ihre (eigenen? )?(erkrankung|krankheit|beschwerden)|'
    r'do you (have|suffer)|have you (had|been diagnosed)|pre-?existing|your (own )?(illness|condition|health)', re.I)

# The FORBIDDEN parts the fixed family question needs ("Welche Erkrankungen …"); everything else still applies.
ILLNESS_QUESTION = re.compile(r'welche[nrs]? (krankheit|erkrankung)\w*|which (illness|disease)\w*', re.I)

# Words in plan texts, follow-ups or memory entries that would reveal the answer.
PERSONAL = re.compile(FAMILY.pattern + r'|vorbelast|vorgeschicht|risiko|\brisk', re.I)


def _bks(entry: dict) -> dict:
    return {**entry, **{code: entry['bs'] for code in BKS if code not in entry}}


QUESTION = _bks({
    'de': 'Gibt es in Ihrer Familie (Eltern, Geschwister) Erkrankungen wie Darmkrebs, Brustkrebs, '
          'Herz-Kreislauf-Erkrankungen oder Diabetes? Die Angabe ist freiwillig.',
    'en': 'Are there illnesses in your family (parents, siblings) such as bowel cancer, breast cancer, heart and '
          'circulatory diseases or diabetes? This information is voluntary.',
    'tr': 'Ailenizde (anne, baba, kardeşler) bağırsak kanseri, meme kanseri, kalp-damar hastalıkları veya diyabet '
          'gibi hastalıklar var mı? Bu bilgiyi vermek isteğe bağlıdır.',
    'uk': 'Чи є у вашій родині (батьки, брати, сестри) захворювання, як-от рак кишківника, рак молочної залози, '
          'серцево-судинні захворювання або діабет? Відповідь добровільна.',
    'bs': 'Postoje li u vašoj porodici (roditelji, braća i sestre) bolesti kao što su rak debelog crijeva, rak dojke, '
          'srčano-žilne bolesti ili dijabetes? Odgovor je dobrovoljan.',
    'ar': 'هل توجد في عائلتك (الوالدان، الإخوة والأخوات) أمراض مثل سرطان القولون أو سرطان الثدي أو أمراض القلب '
          'والأوعية الدموية أو السكري؟ الإجابة اختيارية.'})

WHY = _bks({
    'de': 'Davon hängt ab, welche Vorsorge- und Früherkennungsangebote für Sie besonders sinnvoll sind. '
          'Ihre Angabe wird weder im Gedächtnis noch im Plan gespeichert.',
    'en': 'This determines which check-ups and early detection offers are especially useful for you. '
          'Your answer is not saved in the memory or in the plan.',
    'tr': 'Hangi tarama ve erken tanı hizmetlerinin sizin için özellikle faydalı olduğu buna bağlıdır. '
          'Cevabınız hafızaya veya plana kaydedilmez.',
    'uk': 'Від цього залежить, які профілактичні обстеження та послуги раннього виявлення для вас особливо корисні. '
          'Вашу відповідь не зберігають ні в пам\'яті, ні в плані.',
    'bs': 'Od toga zavisi koji su preventivni pregledi i ponude za rano otkrivanje za vas posebno korisni. '
          'Vaš odgovor se ne čuva ni u memoriji ni u planu.',
    'ar': 'يتوقف على ذلك أيّ الفحوصات الوقائية وعروض الكشف المبكر مفيدة لك بشكل خاص. '
          'لا تُحفظ إجابتك في الذاكرة ولا في الخطة.'})

OPTIONS = _bks({
    'de': ['Darmkrebs', 'Brustkrebs', 'Herz-Kreislauf-Erkrankungen', 'Diabetes', 'Andere Erkrankung',
           'Keine bekannt', 'Möchte ich nicht sagen'],
    'en': ['Bowel cancer', 'Breast cancer', 'Heart and circulatory diseases', 'Diabetes', 'Another illness',
           'None known', 'I would rather not say'],
    'tr': ['Bağırsak kanseri', 'Meme kanseri', 'Kalp-damar hastalıkları', 'Diyabet', 'Başka bir hastalık',
           'Bilinen yok', 'Söylemek istemiyorum'],
    'uk': ['Рак кишківника', 'Рак молочної залози', 'Серцево-судинні захворювання', 'Діабет', 'Інше захворювання',
           'Немає відомих', 'Не хочу говорити'],
    'bs': ['Rak debelog crijeva', 'Rak dojke', 'Srčano-žilne bolesti', 'Dijabetes', 'Druga bolest',
           'Nijedna poznata', 'Ne želim reći'],
    'ar': ['سرطان القولون', 'سرطان الثدي', 'أمراض القلب والأوعية الدموية', 'السكري', 'مرض آخر',
           'لا يوجد مرض معروف', 'لا أريد أن أقول']})

assert set(QUESTION) == set(WHY) == set(OPTIONS) == set(LANGUAGES)

PLANNER_RULES = (
    ' Vorsorge: Geht es um Vorsorge, Früherkennung, Impfungen oder einen Gesundheitscheck und möchte die Person '
    'wissen, welche Vorsorge für sie passt oder sinnvoll ist (auch nach der Antwort „Vorsorge“ auf die Frage nach '
    'Vorsorge, Bewegung oder Ernährung), stelle vor der Suche als einzige Ausnahme genau einmal im Gespräch eine '
    'freiwillige Rückfrage nach Erkrankungen in der Familie: aktion="rueckfrage" mit rueckfrage „Gibt es in Ihrer Familie (Eltern, '
    'Geschwister) Erkrankungen wie Darmkrebs, Brustkrebs, Herz-Kreislauf-Erkrankungen oder Diabetes?“; Wortlaut, '
    'warum und optionen setzt die Oberfläche. Nicht bei konkreten Sachfragen (Kosten, Ort, Termin, Ablauf), nicht, '
    'wenn die Person ihre Familie schon erwähnt hat, und nie ein zweites Mal. Frage nie nach eigenen Diagnosen, '
    'Symptomen oder Vorerkrankungen der Person. Antwortet die Person darauf, wähle aktion="suche": suchfrage fragt '
    'nach Vorsorge-, Früherkennungs- oder Impfangeboten zu den genannten Erkrankungsgruppen (etwa „Welche '
    'Früherkennung von Darmkrebs gibt es, auch bei familiärer Vorbelastung?“), ohne Angehörige zu nennen; bei '
    '„Keine bekannt“, „Andere Erkrankung“ oder „Möchte ich nicht sagen“ allgemein nach der Vorsorgeuntersuchung '
    'und ihren Angeboten, ohne erneut zu fragen. Angaben über Erkrankungen in der Familie kommen nie in merken und '
    'nie in folgefragen.')

EXPLANATION_RULE = (
    'Nennen frage oder nachricht Erkrankungen in der Familie der Person, dann nur, um passende Vorsorge- und '
    'Früherkennungsangebote zu erklären: Erkläre verständlich anhand der Zitate, was das Angebot ist und warum es '
    'einen Mehrwert hat, soweit die Zitate das sagen. Keine Risikoeinschätzung, keine Diagnose, nie „Sie haben ein '
    'erhöhtes Risiko“. Schreibe „Bei familiärer Vorbelastung empfehlen die Quellen …“ nur, wenn ein Zitat die '
    'familiäre Vorbelastung ausdrücklich nennt; sonst verweise darauf, die Familiengeschichte bei der '
    'Vorsorgeuntersuchung mit der Hausärztin oder dem Hausarzt zu besprechen. Wiederhole die Angaben über '
    'Angehörige nicht. ')


def is_family_question(text: str) -> bool:
    """Does a clarification ask about illnesses of relatives (any supported language)?"""
    return isinstance(text, str) and bool(FAMILY.search(text)) and bool(ILLNESS.search(text))


def prevention_context(*texts: str) -> bool:
    return any(isinstance(t, str) and PREVENTION.search(t) for t in texts)


def asked_before(history: list[dict]) -> bool:
    """Was the family question already asked in this chat (it is asked at most once)?"""
    return any(is_family_question(((t.get('antwort') or {}).get('rueckfrage') or {}).get('frage') or '')
               for t in history)


def family_clarification(language: str) -> dict:
    """The fixed, voluntary question with its options; never the model's wording."""
    language = language if language in LANGUAGES else 'de'
    return {'clarification': QUESTION[language], 'why': WHY[language], 'options': list(OPTIONS[language]),
            'language': language}


def allowed(clarification: str, prevention: bool) -> bool | None:
    """True: replace by the fixed family question. False: no clarification. None: not a family/health question."""
    if is_family_question(clarification):
        return prevention and not OWN_HEALTH.search(clarification)
    if prevention and OWN_HEALTH.search(clarification):
        return False
    return None


def without_personal(items: list[str]) -> list[str]:
    """Follow-ups and memory entries never mention relatives, a family history or a risk."""
    return [i for i in items if not PERSONAL.search(i)]


def without_health(items: list[str]) -> list[str]:
    """Memory entries after the family question: nothing about illnesses at all."""
    return [i for i in items if not (ILLNESS.search(i) or PERSONAL.search(i))]


# "Andere Erkrankung", "Keine bekannt", "Möchte ich nicht sagen" (any language) or "weiß nicht":
# general prevention information instead of a model-written search for the reply's wording.
GENERAL_QUESTION = 'Welche Untersuchungen und Früherkennungsangebote umfasst die Vorsorgeuntersuchung?'
_NON_ANSWERS = {o.casefold() for options in OPTIONS.values() for o in options[4:]}
_DECLINE = re.compile(r'nicht sagen|keine angabe|keine bekannt|rather not|prefer not|none known|not say', re.I)


def general_question(message: str) -> str | None:
    """The German search question after a declined or empty answer to the family question, else None."""
    from backend.language import DONT_KNOW_ANY
    text = ' '.join(message.split()).strip(' .!').casefold() if isinstance(message, str) else ''
    if text in _NON_ANSWERS or _DECLINE.search(text) or DONT_KNOW_ANY.search(text):
        return GENERAL_QUESTION
    return None


REDACTED = '[Freiwillige Angabe zur Familie – nicht in den Plan übernehmen]'


def plan_messages(history: list[dict], message: str) -> list[str]:
    """The person's messages for the plan revision, with answers to the family question removed."""
    messages, previous = [], {}
    for turn in [*history, {'frage': message}]:
        asked = is_family_question(((previous.get('antwort') or {}).get('rueckfrage') or {}).get('frage') or '')
        messages.append(REDACTED if asked else turn.get('frage') or '')
        previous = turn
    return messages


def scrub_plan(before: dict, after: dict) -> dict:
    """Changed or new steps never mention relatives or a family history (the answer itself never reaches
    the revision; this also catches the model echoing it from the explanation)."""
    old = {s['id']: s for s in before.get('steps', [])}
    steps = []
    for s in after.get('steps', []):
        if old.get(s['id']) == s:
            steps.append(s)
            continue
        if PERSONAL.search(s.get('title') or ''):
            if s['id'] in old:
                steps.append(old[s['id']])
            continue
        steps.append({**s, 'summary': ''} if PERSONAL.search(s.get('summary') or '') else s)
    return {**after, 'steps': steps}
