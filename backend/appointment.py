"""„Ich möchte einen Arzttermin“: from a general wish to a concrete task, step by step (Use Case §3.3).

Flow (state per demo chat session, see DemoStore.appointment_flow), like the in-chat form flow:
1. Which kind of appointment? (Hausärztin/Hausarzt, Fachärztin/Facharzt – which field –,
   Vorsorgeuntersuchung, Gesundheitszentrum). Only the kind of doctor, never symptoms.
2. Near home? Which place or district? (a place from the Lotse's memory is offered first)
3. Which time of day – vormittags or nachmittags?
Then one search turn: the public tools gather sources (Vertrags-/Wahlärzte, ÖGK health
centres in the region, Vorsorgeuntersuchung, Gesundheitsberatung 1450) and the normal
verified-quote answer runs on them. A fixed route text says honestly what the Lotse can
and cannot do: there is no booking interface and no directory of doctors or free slots in
the knowledge base, so nothing of that is ever invented. The step plan gets an open
„Arzttermin vereinbaren“ step, which offers the calendar reminder (.ics) in the frontend.

Answers in the flow are read with fixed patterns (no model call). The flow state holds only
the kind of appointment, a place name and the time of day.
"""
from dataclasses import dataclass, field
import re

from backend.models import AnswerResponse, Clarification, EvidenceHit
from backend.safety import complaint, medical_decision

DONT_KNOW = 'Das weiß ich nicht'
OTHER_PLACE = 'Anderer Ort'
ANYWHERE = 'Egal wo'
MAX_HITS = 6

_FOLD = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})


def fold(text: str) -> str:
    return ' '.join(text.casefold().translate(_FOLD).split()) if isinstance(text, str) else ''


# -- what kind of doctor ------------------------------------------------------
# (key, pattern on folded text, display name). Order matters: specific before general.
FIELDS = [
    ('haut', r'haut ?(arzt|aerzt|klinik)|dermatolog|^haut\b', 'Hautärztin/Hautarzt'),
    ('augen', r'augen ?(arzt|aerzt|heilkunde)|^augen\b', 'Augenheilkunde'),
    ('frauen', r'frauen ?(arzt|aerzt|heilkunde)|gynaekolog|^frauen\b', 'Frauenheilkunde'),
    ('hno', r'\bhno\b|hals-? ?nasen|ohren ?(arzt|aerzt)', 'Hals-Nasen-Ohren-Heilkunde'),
    ('orthopaedie', r'orthopaed', 'Orthopädie'),
    ('urologie', r'urolog', 'Urologie'),
    ('innere', r'internist|innere medizin', 'Innere Medizin'),
    ('kinder', r'kinder ?(arzt|aerzt|heilkunde)', 'Kinder- und Jugendheilkunde'),
    ('zahn', r'zahn ?(arzt|aerzt|medizin|ambulatorium)|kieferorthop|^zahn\b', 'Zahnmedizin'),
    ('neurologie', r'neurolog', 'Neurologie'),
    ('psychiatrie', r'psychiat', 'Psychiatrie'),
    ('lunge', r'lungen ?(arzt|aerzt|heilkunde)|pneumolog', 'Lungenheilkunde'),
    ('kardiologie', r'kardiolog', 'Kardiologie'),
    ('radiologie', r'radiolog|roentgen|mammogra', 'Radiologie'),
    ('chirurgie', r'chirurg', 'Chirurgie'),
]
KINDS = {'hausarzt': 'Hausärztin/Hausarzt', 'facharzt': 'Fachärztin/Facharzt', 'vorsorge': 'Vorsorgeuntersuchung',
         'gesundheitszentrum': 'Gesundheitszentrum der Sozialversicherung', 'unklar': 'Arzttermin'}
ART_OPTIONS = ['Hausärztin/Hausarzt', 'Fachärztin/Facharzt', 'Vorsorgeuntersuchung']
FACH_OPTIONS = ['Hautärztin/Hautarzt', 'Augenärztin/Augenarzt', 'Frauenärztin/Frauenarzt']

DOCTOR = (r'(arzt|aerzt|ordination|gesundheitszentrum|vorsorgeuntersuchung|gesundenuntersuchung|dermatolog|gynaekolog|'
          r'orthopaed|urolog|internist|neurolog|radiolog|\bhno\b)')
DONT_KNOW_TEXT = re.compile(r'wei(ss|ß)\s+(ich\s+)?nicht|keine ahnung|unklar|unsicher')
NEGATION = re.compile(r'\b(nicht|nie|kein(e|en|em|er|es)?|abbrechen|stopp?)\b')
# Asking *about* doctors (costs, referrals, prescriptions) is a normal question, not a search for a doctor.
ABOUT = re.compile(r'kosten|zahl|erstatt|ersetz|honorar|rezept|krankmeldung|krankenstand|ueberweisung|befund|'
                   r'\bob\b|was (ist|sind|bedeutet)|unterschied|selbstbehalt')
SEARCH = re.compile(r'\b(ich suche|suche ich|such(e|en)? (mir )?(einen|eine|ein)|wo finde ich|wie finde ich|finde(n)? (ich )?'
                    r'(einen|eine)|brauche (einen|eine|ein)|benoetige (einen|eine))\b')
BOOK = re.compile(r'\b(vereinbar\w*|buch(en|st|e)?|ausmach\w*|reservier\w*|organisier\w*)\b')


def is_appointment_request(message: str) -> bool:
    """A wish for a doctor's appointment or to find a doctor; not a question about doctors' costs or rules."""
    text = fold(message)
    if not text or NEGATION.search(text) or medical_decision(message):
        return False
    if re.search(r'(arzt|aerzte|aerztinnen)termin', text):
        return True
    if not re.search(DOCTOR, text):
        return False
    if re.search(r'\btermin', text):
        return True
    return bool(SEARCH.search(text)) and not ABOUT.search(text)


def is_booking_request(message: str) -> bool:
    """„Kannst du den Termin für mich vereinbaren?“"""
    text = fold(message)
    return bool(re.search(r'termin', text) and BOOK.search(text)
                and re.search(r'\b(kannst|koenntest|koennen|koennten|bitte)\b|fuer mich', text))


def is_cancel(message: str) -> bool:
    return bool(re.search(r'\b(abbrechen|abbruch|stopp?|vergiss (es|das)|lass (es|das)|kein termin|doch nicht)\b',
                          fold(message)))


def parse_kind(text: str) -> tuple[str | None, str | None]:
    """(kind, field) named in a folded message; field only for Fachärztin/Facharzt."""
    for _, pattern, name in FIELDS:
        if re.search(pattern, text):
            return 'facharzt', name
    if re.search(r'vorsorge|gesundenuntersuchung|check ?-?up', text):
        return 'vorsorge', None
    if re.search(r'gesundheitszentrum', text):
        return 'gesundheitszentrum', None
    if re.search(r'haus ?(arzt|aerzt)|allgemeinmedizin|praktische[nr]? (arzt|aerzt)', text):
        return 'hausarzt', None
    if re.search(r'fach ?(arzt|aerzt)|spezialist', text):
        return 'facharzt', None
    return None, None


# -- where ----------------------------------------------------------------------
VIENNA = ['Innere Stadt', 'Leopoldstadt', 'Landstraße', 'Wieden', 'Margareten', 'Mariahilf', 'Neubau', 'Josefstadt',
          'Alsergrund', 'Favoriten', 'Simmering', 'Meidling', 'Hietzing', 'Penzing', 'Rudolfsheim-Fünfhaus',
          'Ottakring', 'Hernals', 'Währing', 'Döbling', 'Brigittenau', 'Floridsdorf', 'Donaustadt', 'Liesing']
# (name, region searched for health centres). Longer names first: „Wiener Neustadt“ before „Wien“.
PLACES = [
    ('Wiener Neustadt', 'Niederösterreich'), ('St. Pölten', 'Niederösterreich'), ('Niederösterreich', 'Niederösterreich'),
    ('Oberösterreich', 'Oberösterreich'), ('Wien', 'Wien'), ('Graz', 'Graz'), ('Linz', 'Linz'),
    ('Klagenfurt', 'Klagenfurt'), ('Salzburg', 'Salzburg'), ('Innsbruck', 'Innsbruck'), ('Bregenz', 'Bregenz'),
    ('Eisenstadt', 'Eisenstadt'), ('Villach', 'Villach'), ('Wels', 'Wels'), ('Steyr', 'Steyr'), ('Leoben', 'Leoben'),
    ('Dornbirn', 'Dornbirn'), ('Feldkirch', 'Feldkirch'), ('Baden', 'Baden'), ('Krems', 'Krems'),
    ('Steiermark', 'Steiermark'), ('Kärnten', 'Kärnten'), ('Tirol', 'Tirol'), ('Vorarlberg', 'Vorarlberg'),
    ('Burgenland', 'Burgenland')]


def _place(name: str, region: str) -> dict:
    return {'name': name, 'region': region}


def parse_place(text: str) -> dict | None:
    """A known place or Vienna district in a folded message, or None. Street addresses are never kept."""
    for district in VIENNA:
        if re.search(rf'\b{re.escape(fold(district))}\b', text):
            return _place(f'Wien-{district}', 'Wien')
    match = re.search(r'\b(\d{1,2})\. ?bezirk\b', text) or re.search(r'\b1(\d{2})0\b', text)
    if match and 1 <= int(match.group(1)) <= len(VIENNA):
        return _place(f'Wien-{VIENNA[int(match.group(1)) - 1]}', 'Wien')
    for name, region in PLACES:
        if re.search(rf'\b{re.escape(fold(name))}\b', text):
            return _place(name, region)
    return None


def free_place(message: str) -> dict | None:
    """A short free-text answer to „In welchem Ort?“ (unknown towns), without digits or street names."""
    text = ' '.join(message.split()).strip(' .!')
    text = re.sub(r'^(ich wohne |wohne |ich bin |am liebsten |gerne |bitte )?(in |im |bei )(der |dem )?', '', text,
                  flags=re.I)
    if (not text or '?' in text or len(text) > 40 or len(text.split()) > 4 or re.search(r'\d', text)
            or re.search(r'stra(ss|ß)e|gasse|weg\b|platz\b', text, re.I) or DONT_KNOW_TEXT.search(fold(text))):
        return None
    return _place(text, text)


def memory_place(memories) -> dict | None:
    """A place the person told the Lotse to remember („Wohnt in Graz“)."""
    for memory in memories or ():
        text = fold(memory.get('text', '') if isinstance(memory, dict) else str(memory))
        if re.search(r'wohn|lebt|zuhause|zu hause|daheim|wohnort|bundesland', text):
            place = parse_place(text)
            if place:
                return place
    return None


# -- when -------------------------------------------------------------------------
def parse_time(text: str) -> str | None:
    if re.search(r'vormittag|morgens|in der frueh|frueh am|\bfrueh\b', text):
        return 'vormittags'
    if re.search(r'nachmittag|abends?\b|nach der arbeit', text):
        return 'nachmittags'
    if re.search(r'(zeit|uhrzeit|tageszeit) (ist )?egal|wann immer|egal wann', text):
        return 'egal'
    return None


# -- flow ---------------------------------------------------------------------------
def kind_text(flow: dict) -> str:
    if flow.get('art') == 'facharzt' and flow.get('fach') not in (None, 'unklar'):
        return flow['fach']
    return KINDS.get(flow.get('art') or 'unklar', 'Arzttermin')


def short_task(flow: dict) -> str:
    """„Hautärztin/Hautarzt, Wien-Favoriten, nachmittags“ – for the plan and the route text."""
    parts = [kind_text(flow)]
    if flow.get('ort'):
        parts.append(flow['ort']['name'])
    if flow.get('zeit') in ('vormittags', 'nachmittags'):
        parts.append(flow['zeit'])
    return ', '.join(parts)


def next_slot(flow: dict) -> str | None:
    if not flow.get('art'):
        return 'art'
    if flow['art'] == 'facharzt' and not flow.get('fach'):
        return 'fach'
    if not flow.get('ort') and not flow.get('ort_egal'):
        return 'ort'
    if not flow.get('zeit'):
        return 'zeit'
    return None


def absorb(flow: dict, message: str, *, asked: str | None = None, options=()) -> bool:
    """Take every detail the message names. True if the slot that was asked got an answer."""
    text = fold(message)
    kind, field_ = parse_kind(text)
    if kind and (not flow.get('art') or flow['art'] in ('unklar', 'facharzt')):
        flow['art'] = kind
        if field_:
            flow['fach'] = field_
    place = parse_place(text)
    if place:
        flow['ort'], flow['ort_egal'] = place, False
    when = parse_time(text)
    if when:
        flow['zeit'] = when
    dont_know = bool(DONT_KNOW_TEXT.search(text))
    if asked == 'art' and not flow.get('art') and dont_know:
        flow['art'] = 'unklar'
    elif asked == 'fach' and not flow.get('fach'):
        if dont_know:
            flow['fach'] = 'unklar'
        elif fold(message) not in [fold(o) for o in options]:
            # A field the patterns do not know (e.g. „Endokrinologie“): keep the short name, never symptoms.
            name = ' '.join(message.split()).strip(' .!')
            if name and '?' not in name and len(name) <= 40 and len(name.split()) <= 3 and not complaint(message):
                flow['fach'] = name
    elif asked == 'ort' and not flow.get('ort'):
        if re.search(r'egal|ueberall|wo auch immer', text) or dont_know:
            flow['ort_egal'] = True
        elif text != fold(OTHER_PLACE) and not re.search(r'naehe|anderer ort|woanders', text):
            place = free_place(message)
            if place:
                flow['ort'] = place
    elif asked == 'zeit' and not flow.get('zeit') and (
            dont_know or re.search(r'^(egal|beides|flexibel|jederzeit|ist (mir )?egal|immer)\b', text)):
        flow['zeit'] = 'egal'
    filled = {'art': bool(flow.get('art')), 'fach': bool(flow.get('fach')),
              'ort': bool(flow.get('ort') or flow.get('ort_egal')), 'zeit': bool(flow.get('zeit'))}
    return filled.get(asked, False)


@dataclass
class Turn:
    """answer: AnswerResponse or Search (None = not an appointment turn); stage and flow are for the step plan."""
    answer: object = None
    stage: str | None = None
    flow: dict | None = None


@dataclass
class Search:
    """Last turn of the flow: search these sources and answer with verified quotes."""
    question: str
    hits: list[EvidenceHit]
    route: str
    follow_ups: list[str] = field(default_factory=list)


def route_text(flow: dict) -> str:
    """Fixed text: the concrete task and what the Lotse can and cannot do. Never a fact about doctors."""
    lines = [f'Ihr Auftrag: Termin – {short_task(flow)}.',
             'Einen Termin buchen kann ich nicht, und freie Termine oder einzelne Ordinationen kenne ich nicht. '
             'Vereinbaren Sie den Termin direkt bei der Ordination oder Einrichtung'
             + (f' und fragen Sie nach einem Termin {"am Vormittag" if flow["zeit"] == "vormittags" else "am Nachmittag"}'
                if flow.get('zeit') in ('vormittags', 'nachmittags') else '')
             + (' und ob Sie dafür eine Überweisung brauchen' if flow.get('art') == 'facharzt' else '') + '.']
    if flow.get('art') == 'unklar' or flow.get('fach') == 'unklar':
        lines.append('Wenn Sie nicht wissen, wohin: Erste Anlaufstelle ist in der Regel Ihre Hausärztin oder Ihr '
                     'Hausarzt; bei Unsicherheit hilft die Gesundheitsberatung 1450.')
    lines.append('Im Plan steht der Schritt „Arzttermin vereinbaren“ – dort können Sie sich eine Erinnerung in den '
                 'Kalender legen.')
    return ' '.join(lines)


def search_question(flow: dict) -> str:
    where = f' in {flow["ort"]["name"]}' if flow.get('ort') else ''
    if flow.get('art') == 'vorsorge':
        return f'Wo kann ich{where} einen Termin für die Vorsorgeuntersuchung vereinbaren?'
    who = {'hausarzt': 'einer Hausärztin oder einem Hausarzt',
           'gesundheitszentrum': 'einem Gesundheitszentrum der Sozialversicherung'}.get(flow.get('art'))
    if flow.get('art') == 'facharzt':
        who = 'einer Fachärztin oder einem Facharzt' + (
            f' ({flow["fach"]})' if flow.get('fach') not in (None, 'unklar') else '')
    question = f'Wo bekomme ich{where} einen Arzttermin bei {who or "einer Ärztin oder einem Arzt"}, und was gilt für ' \
               'Vertragsärzte und Wahlärzte?'
    if flow.get('art') == 'unklar' or flow.get('fach') == 'unklar':
        question += ' Wer hilft, wenn ich nicht weiß, wohin?'
    return question


class AppointmentChat:
    def __init__(self, assistant, store, service_factory):
        self.assistant, self._store, self.service = assistant, store, service_factory

    @property
    def store(self):
        return self._store()

    def _model(self):
        return self.assistant.settings.openai_model

    def reply(self, text):
        return AnswerResponse(status='direkt', antwort=text, quellen=[], aussagen=[], modell=self._model())

    def ask(self, principal, flow, memories, prefix=''):
        slot = next_slot(flow)
        flow['frage'] = slot
        if slot == 'art':
            frage, warum, optionen = ('Worum geht es bei dem Termin?',
                                      'Davon hängt ab, wo Sie den Termin bekommen. Ich frage nur nach der Art der '
                                      'Ärztin oder des Arztes, nicht nach Beschwerden.', [*ART_OPTIONS, DONT_KNOW])
        elif slot == 'fach':
            frage, warum, optionen = ('Zu welcher Fachrichtung möchten Sie?',
                                      'Danach richte ich die Suche aus. Bitte nur die Fachrichtung, keine Beschwerden.',
                                      [*FACH_OPTIONS, DONT_KNOW])
        elif slot == 'ort':
            known = None if flow.get('ort_frei') else memory_place(memories)
            if known:
                frage, optionen = f'Soll der Termin in Ihrer Nähe sein – also in {known["name"]}?', [
                    f'Ja, in {known["name"]}', OTHER_PLACE, ANYWHERE]
            else:
                frage, optionen = 'Soll der Termin möglichst in Ihrer Nähe sein? In welchem Ort oder Bezirk?', [ANYWHERE]
            warum = ('Dann suche ich Anlaufstellen der Sozialversicherung in dieser Region. Schreiben Sie zum Beispiel '
                     '„Graz“ oder „Wien-Favoriten“ – keine Adresse.')
        else:
            frage, warum, optionen = ('Welche Zeiten passen Ihnen – vormittags oder nachmittags?',
                                      'Das nehme ich in Ihren Plan auf, damit Sie bei der Terminvereinbarung danach '
                                      'fragen können.', ['Vormittags', 'Nachmittags', 'Egal'])
        self.store.save_appointment_flow(principal, flow)
        frage = f'{prefix}{frage}'
        return AnswerResponse(status='rueckfrage', antwort=frage, quellen=[], aussagen=[], modell=self._model(),
                              rueckfrage=Clarification(frage=frage, warum=warum, optionen=optionen))

    async def _tool(self, name, arguments):
        from backend.agent import evidence_from
        outcome = await self.service().execute(name, arguments)
        if outcome.status != 200:
            return []
        try:
            hits = evidence_from(name, arguments, outcome.payload)
        except (KeyError, TypeError):
            return []
        if name == 'search_knowledge':
            hits = [await self._whole_page(hit) for hit in hits]
        return hits

    async def _whole_page(self, hit):
        """Search passages start at the top of a page; the matching text may come later on it."""
        if hit.read.get('tool') != 'read_source_page':
            return hit
        outcome = await self.service().execute('read_source_page', hit.read.get('args') or {})
        content = outcome.payload.get('content') if outcome.status == 200 else None
        if not isinstance(content, str) or len(content) <= len(hit.excerpt) or len(content) > 8000:
            return hit
        return hit.model_copy(update={'excerpt': content})

    async def evidence(self, flow) -> list[EvidenceHit]:
        """Public sources only: rules for Vertrags-/Wahlärzte, health centres in the region, matching benefits."""
        calls = [('search_knowledge', {'query': 'Ärztliche Hilfe freie Arztwahl Vertragsärztinnen Vertragsärzte '
                                                'Wahlärztinnen Wahlärzte e-card Überweisungsschein',
                                       'limit': 2, 'source_types': ['guide']})]
        if flow.get('ort'):
            place = flow['ort']
            query = f'Mein Gesundheitszentrum {place["region"]} Tel.'
            if place['name'] != place['region']:
                query += f' {place["name"]}'
            calls.append(('search_knowledge', {'query': query, 'limit': 2, 'source_types': ['guide']}))
        if flow.get('art') in ('facharzt', 'gesundheitszentrum'):
            calls.append(('search_knowledge', {'query': 'Meine Gesundheitszentren Fachrichtungen Wien Linz Klagenfurt Graz',
                                               'limit': 1, 'source_types': ['guide']}))
        if flow.get('art') == 'vorsorge':
            calls.insert(0, ('get_benefit', {'benefit_id': 'vorsorgeuntersuchung'}))
        if flow.get('art') == 'unklar' or flow.get('fach') == 'unklar':
            calls.append(('get_benefit', {'benefit_id': 'telefonische_gesundheitsberatung_1450'}))
        hits, seen = [], set()
        for name, arguments in calls:
            for hit in await self._tool(name, arguments):
                key = (hit.citation, hit.excerpt[:200])
                if key not in seen and len(hits) < MAX_HITS:
                    seen.add(key)
                    hits.append(hit)
        return hits

    async def finish(self, principal, flow):
        self.store.save_appointment_flow(principal, None)
        return Search(question=search_question(flow), hits=await self.evidence(flow), route=route_text(flow),
                      follow_ups=['Brauche ich eine Überweisung?', 'Was zahlt die Kasse beim Wahlarzt?',
                                  'Wann hilft die Gesundheitsberatung 1450?'])

    async def turn(self, principal, message, memories=(), plan=None) -> Turn:
        """One chat turn of the appointment flow; Turn() (no answer) if the message is not part of it."""
        flow = self.store.appointment_flow(principal)
        if flow is None:
            booking = is_booking_request(message)
            if booking and any(s['id'] == 'termin-vereinbaren' for s in (plan or {}).get('steps', [])):
                return Turn(self.reply(
                    'Einen Termin für Sie vereinbaren kann ich leider nicht: Ich habe keinen Zugang zu Terminkalendern '
                    'und kenne keine freien Termine. Bitte rufen Sie selbst bei der Ordination oder Einrichtung an. '
                    'Im Plan finden Sie den Schritt „Arzttermin vereinbaren“ mit einer Kalender-Erinnerung.'))
            if not (booking or is_appointment_request(message)):
                return Turn()
            flow = {'art': None, 'fach': None, 'ort': None, 'ort_egal': False, 'zeit': None}
            absorb(flow, message)
            if next_slot(flow) is None:
                return Turn(await self.finish(principal, flow), 'fertig', flow)
            prefix = 'Einen Termin buchen kann ich nicht, aber ich helfe Ihnen bei der Suche. ' if booking else ''
            return Turn(self.ask(principal, flow, memories, prefix), 'fragen', flow)
        if is_cancel(message):
            self.store.save_appointment_flow(principal, None)
            return Turn(self.reply('In Ordnung, ich habe die Terminsuche beendet. Was kann ich sonst für Sie tun?'),
                        'abgebrochen')
        if medical_decision(message) or complaint(message):
            # Symptoms and medical decisions are never handled here: the normal route answers them.
            self.store.save_appointment_flow(principal, None)
            return Turn()
        if is_booking_request(message):
            return Turn(self.ask(principal, flow, memories,
                                 'Einen Termin buchen kann ich nicht, aber ich helfe Ihnen bei der Suche. '), 'fragen', flow)
        asked = flow.get('frage')
        text = fold(message)
        other_place = asked == 'ort' and bool(re.search(r'anderer ort|woanders', text))
        if other_place:
            flow['ort_frei'] = True
        elif asked == 'ort' and not flow.get('ort_frei') and re.match(r'^ja\b', text):
            flow['ort'] = memory_place(memories)
        answered = absorb(flow, message, asked=asked, options=FACH_OPTIONS if asked == 'fach' else ())
        if answered:
            flow['versuche'] = 0
        elif message.strip().endswith('?'):
            # A new question: leave the appointment flow, the normal chat answers it.
            self.store.save_appointment_flow(principal, None)
            return Turn()
        elif not other_place:
            if flow.get('versuche', 0) >= 1:
                # Asked twice: go on without this detail instead of asking a third time.
                key, value = {'art': ('art', 'unklar'), 'fach': ('fach', 'unklar'), 'ort': ('ort_egal', True),
                              'zeit': ('zeit', 'egal')}.get(asked, ('zeit', 'egal'))
                flow[key], flow['versuche'] = value, 0
            else:
                flow['versuche'] = flow.get('versuche', 0) + 1
        if next_slot(flow) is None:
            return Turn(await self.finish(principal, flow), 'fertig', flow)
        return Turn(self.ask(principal, flow, memories), 'fragen', flow)
