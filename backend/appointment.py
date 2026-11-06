"""„Ich möchte einen Arzttermin“: from a general wish to a concrete task, step by step (Use Case §3.3).

Flow (state per demo chat session, see DemoStore.appointment_flow), like the in-chat form flow:
1. Which kind of appointment? (Hausärztin/Hausarzt, Fachärztin/Facharzt – which field –,
   Vorsorgeuntersuchung, Gesundheitszentrum). Only the kind of doctor, never symptoms.
2. Near home? Which place or district? (a place from the Lotse's memory is offered first)
3. Which time of day – vormittags or nachmittags?
Then one search turn: the public tools gather sources (Vertrags-/Wahlärzte, ÖGK health
centres in the region, Vorsorgeuntersuchung, Gesundheitsberatung 1450) and the normal
verified-quote answer runs on them. The address lines of the health centres for the chosen
place and the basic rules for doctors are also quoted word for word from those pages, without
a model. A fixed route text says honestly what the Lotse can and cannot do: there is no
booking interface and no directory of single doctors or free slots in the knowledge base, so
nothing of that is ever invented; a place without a health centre in the sources is said as such.
A short request that names the kind of doctor and a place or time („Hautarzt Wien“) starts the
flow like „Ich möchte einen Arzttermin“. A bare „Kannst du einen Termin vorbereiten?“ during an active
case of the step plan (e.g. Medizinische Rehabilitation) takes that case as the purpose (Case Manager:
Dokument → Einrichtung → Termin): the kind of doctor is not asked again, facilities quoted in the last
answer are offered as the place, and the steps belong to that case. The step plan gets an open
„Arzttermin vereinbaren“ step, which offers the calendar reminder (.ics) in the frontend.

Answers in the flow are read with fixed patterns (no model call). The flow state holds only
the kind of appointment, a place name and the time of day.
"""
from dataclasses import dataclass, field
import re

from backend.models import AnswerClaim, AnswerResponse, AnswerSource, Clarification, EvidenceHit
from backend.safety import complaint, medical_decision

DONT_KNOW = 'Das weiß ich nicht'
OTHER_PLACE = 'Anderer Ort'
OTHER_FACILITY = 'Andere Einrichtung'
ANYWHERE = 'Egal wo'
MAX_HITS = 7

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
# A doctor search without „Termin“ or a search verb: „Hautarzt Wien“, „Hausärztin Graz vormittags“, „Hautarzt suchen“.
FIND = re.compile(r'\b(such\w*|find\w*|gesucht|wo gibt es|gibt es (in|im|bei)\b)')
INFO = re.compile(r'kost|preis|oeffnungszeit|telefonnummer|adresse|kontakt|kassenvertrag|vertrag\b|wahlarzt|warum|wieso|'
                  r'muss ich|darf ich|brauche ich|bekomme ich|kann ich|soll ich|wie lange|wie viel')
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
    if ABOUT.search(text):
        return False
    if SEARCH.search(text):
        return True
    # A named kind of doctor plus a place, a time of day or „suchen/finden“ is a search, not a question about doctors.
    kind, _ = parse_kind(text)
    return bool(kind and not INFO.search(text) and (parse_place(text) or parse_time(text) or FIND.search(text)))


def is_booking_request(message: str) -> bool:
    """„Kannst du den Termin für mich vereinbaren?“"""
    text = fold(message)
    return bool(re.search(r'termin', text) and BOOK.search(text)
                and re.search(r'\b(kannst|koenntest|koennen|koennten|bitte)\b|fuer mich', text))


# „Kannst du einen Termin vorbereiten?“, „Ich brauche einen Termin“ – without a kind of doctor.
CASE_REQUEST = re.compile(r'\btermin\w* (\w+ ){0,3}?(vorbereit|vereinbar|buch|ausmach|reservier|organisier)|'
                          r'\b(brauche|moechte|will|wuerde gern) (\w+ ){0,3}?termin')
QUESTION_START = re.compile(r'^(was|wann|wie|wo|warum|wieso|welche\w*)\b')
# Cases without an appointment of their own: the doctor flow or the normal chat answers them.
NO_CASE_TERMIN = {'telefonische_gesundheitsberatung_1450'}


def is_case_request(message: str) -> bool:
    """A wish for an appointment that names no kind of doctor; only used while a case is active."""
    text = fold(message)
    return bool(text and CASE_REQUEST.search(text) and not QUESTION_START.match(text) and not NEGATION.search(text)
                and not re.search(DOCTOR, text) and not medical_decision(message))


def plan_case(plan) -> dict | None:
    """The active case of the step plan ({'id', 'name'} of its benefit step), or None."""
    steps = (plan or {}).get('steps') or []
    cases = list(dict.fromkeys(s['ref'].get('benefit_id') for s in steps
                               if s.get('ref', {}).get('benefit_id') and not s['id'].startswith('termin-')))
    if not cases:
        return None
    active = plan.get('active') if plan.get('active') in cases else cases[-1]
    names = [s['title'] for s in steps if s.get('kind') == 'leistung' and s['ref'].get('benefit_id') == active]
    if active in NO_CASE_TERMIN or not names:
        return None
    return {'id': active, 'name': names[0]}


# A facility of the last answer: „Mein Peterhof, Baden“, „Mein Gesundheitszentrum … 1070 Wien, Andreasgasse 3 Tel.“.
NAMED = re.compile(r'^Mein (?!Zahng)(?P<name>[^\n,•]+?)(?: \d{4} (?P<ort>[^,\n]+),|, (?P<stadt>[^\n,•]+))', re.M)
MAX_NAMED = 3


def named_facilities(history) -> list[dict]:
    """Facilities quoted in the last answer, so „dort einen Termin“ needs no new search for a place."""
    last = (history[-1].get('antwort') or {}) if history else {}
    found = []
    for claim in last.get('aussagen') or []:
        for match in NAMED.finditer(claim.get('beleg') or ''):
            ort = (match['ort'] or match['stadt']).strip()
            name = f'{match["name"].strip()}, {ort}'
            if name not in [f['name'] for f in found] and len(found) < MAX_NAMED:
                found.append({'name': name, 'ort': ort})
    return found


def history_place(history) -> dict | None:
    """The newest place the person named in this chat („ÖGK-versichert in Wien“), offered, never assumed."""
    for turn_ in reversed(history or []):
        place = parse_place(fold(turn_.get('frage', '')))
        if place:
            return place
    return None


def start_case(flow: dict, case: dict, history) -> None:
    if case['id'] == 'vorsorgeuntersuchung':
        flow['art'] = 'vorsorge'
        return
    flow.update(art='fall', fall=case['id'], fall_name=case['name'], einrichtungen=named_facilities(history),
                ort_vorschlag=history_place(history))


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


# Bundesland of each searched region: the address pages of the sources are grouped under these headings.
LAND = {'Wien': 'Wien', 'Niederösterreich': 'Niederösterreich', 'Oberösterreich': 'Oberösterreich',
        'Graz': 'Steiermark', 'Linz': 'Oberösterreich', 'Klagenfurt': 'Kärnten', 'Salzburg': 'Salzburg',
        'Innsbruck': 'Tirol', 'Bregenz': 'Vorarlberg', 'Eisenstadt': 'Burgenland', 'Villach': 'Kärnten',
        'Wels': 'Oberösterreich', 'Steyr': 'Oberösterreich', 'Leoben': 'Steiermark', 'Dornbirn': 'Vorarlberg',
        'Feldkirch': 'Vorarlberg', 'Baden': 'Niederösterreich', 'Krems': 'Niederösterreich',
        'Steiermark': 'Steiermark', 'Kärnten': 'Kärnten', 'Tirol': 'Tirol', 'Vorarlberg': 'Vorarlberg',
        'Burgenland': 'Burgenland'}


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
    if flow.get('art') == 'fall':
        return flow.get('fall_name') or 'Termin'
    if flow.get('art') == 'facharzt' and flow.get('fach') not in (None, 'unklar'):
        return flow['fach']
    return KINDS.get(flow.get('art') or 'unklar', 'Arzttermin')


def short_task(flow: dict) -> str:
    """„Hautärztin/Hautarzt, Wien-Favoriten, nachmittags“ – for the plan and the route text."""
    parts = [kind_text(flow)]
    if flow.get('einrichtung'):
        parts.append(flow['einrichtung'])
    elif flow.get('ort'):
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
    if kind and (not flow.get('art') or flow['art'] in ('unklar', 'facharzt', 'fall')):
        if flow.get('art') == 'fall':
            # A named kind of doctor replaces the case as the purpose.
            for key in ('fall', 'fall_name', 'einrichtungen', 'einrichtung', 'ort_vorschlag'):
                flow.pop(key, None)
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
    # Verbatim lines from the hits (health centres of the region, rules for doctors), selected without a model.
    claims: list[AnswerClaim] = field(default_factory=list)


def _centre(flow: dict) -> str:
    return 'Zahngesundheitszentrum' if flow.get('fach') == 'Zahnmedizin' else 'Gesundheitszentrum'


def route_text(flow: dict, found: str | None = None) -> str:
    """Fixed text: the concrete task and what the Lotse can and cannot do. Never a fact about doctors.

    found: what the sources name for the chosen place – 'ort' (a health centre there), 'region' (only elsewhere
    in Vienna), 'keine' (nothing for this place); None says nothing about the region.
    """
    if flow.get('art') == 'fall':
        return case_route_text(flow)
    lines = [f'Ihr Auftrag: Termin – {short_task(flow)}.',
             'Einen Termin buchen kann ich nicht, und freie Termine oder einzelne Ordinationen kenne ich nicht. '
             'Vereinbaren Sie den Termin direkt bei der Ordination oder Einrichtung'
             + (f' und fragen Sie nach einem Termin {"am Vormittag" if flow["zeit"] == "vormittags" else "am Nachmittag"}'
                if flow.get('zeit') in ('vormittags', 'nachmittags') else '')
             + (' und ob Sie dafür eine Überweisung brauchen' if flow.get('art') == 'facharzt' else '') + '.']
    place, centre = (flow.get('ort') or {}).get('name'), _centre(flow)
    if place and found in ('ort', 'region'):
        where = (f'Laut meinen Quellen gibt es ein {centre} der ÖGK in {place}' if found == 'ort' else
                 f'Für {place} selbst finde ich in meinen Quellen kein {centre} der ÖGK, aber in '
                 f'{flow["ort"]["region"]}')
        lines.append(f'{where} – Adresse und Telefonnummer stehen in den Belegen. '
                     'Ob man Ihnen dort weiterhilft und wann es Termine gibt, fragen Sie bitte telefonisch nach.')
    elif place and found == 'keine':
        lines.append(f'Für {place} habe ich in meinen Quellen keine Einrichtung der Sozialversicherung gefunden; '
                     'konkrete Ordinationen oder Adressen in Ihrer Region kann ich Ihnen daher nicht nennen.')
    if flow.get('art') == 'unklar' or flow.get('fach') == 'unklar':
        lines.append('Wenn Sie nicht wissen, wohin: Erste Anlaufstelle ist in der Regel Ihre Hausärztin oder Ihr '
                     'Hausarzt; bei Unsicherheit hilft die Gesundheitsberatung 1450.')
    lines.append('Im Plan steht der Schritt „Arzttermin vereinbaren“ – dort können Sie sich eine Erinnerung in den '
                 'Kalender legen.')
    return ' '.join(lines)


def _afternoon(flow: dict) -> str:
    return (f' und fragen Sie nach einem Termin {"am Vormittag" if flow["zeit"] == "vormittags" else "am Nachmittag"}'
            if flow.get('zeit') in ('vormittags', 'nachmittags') else '')


def case_route_text(flow: dict) -> str:
    """Fixed text for an appointment of the active case: the task, no booking, no fact about the facility."""
    where = 'bei der Einrichtung' if flow.get('einrichtung') else 'bei der zuständigen Stelle oder Einrichtung'
    return ' '.join([
        f'Ihr Auftrag: Termin – {short_task(flow)}.',
        'Einen Termin buchen kann ich nicht, und freie Termine kenne ich nicht. '
        f'Vereinbaren Sie den Termin bitte direkt {where}{_afternoon(flow)}.',
        'Fragen Sie dabei auch, was vor dem Termin erledigt sein muss.',
        f'Im Plan steht bei „{flow.get("fall_name") or "Ihrem Anliegen"}“ der Schritt „Termin vereinbaren“ – dort können '
        'Sie sich eine Erinnerung in den Kalender legen.'])


def search_question(flow: dict) -> str:
    if flow.get('art') == 'fall':
        where = (f' bei {flow["einrichtung"]}' if flow.get('einrichtung') else
                 f' in {flow["ort"]["name"]}' if flow.get('ort') else '')
        return f'Wie bekomme ich{where} einen Termin für {flow.get("fall_name")}, und was muss vorher erledigt sein?'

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


# One address line of the sources: „Mein Gesundheitszentrum Favoriten 1100 Wien, Wienerbergstraße 13 Tel. …“.
# „… für Physikalische Medizin …“ is a therapy centre, not a place for a doctor's appointment.
FACILITY = re.compile(r'^Mein (?P<zahn>Zahng|G)esundheitszentrum (?!für )(?P<name>[^\n]+?) (?P<plz>\d{4}) '
                      r'(?P<ort>[^,\n]+),[^\n]*\bTel\.[^\n]*$', re.M)
# Rules for doctors' appointments, quoted only where a hit contains them word for word.
RULES = [re.compile(r'Im Erkrankungsfall haben Sie grundsätzlich freie Arztwahl\.[^.\n]*Vertragsärzt[^.\n]*\.'),
         re.compile(r'Die Gesundheitseinrichtungen der ÖGK stehen Versicherten aller Kassen zur Verfügung\.')]
MAX_FACILITIES = 4


def facilities(flow: dict, hits) -> tuple[list[AnswerClaim], str | None]:
    """Address lines of health centres for the chosen place, quoted verbatim from the hits, and where they are."""
    place = flow.get('ort')
    if not place:
        return [], None
    zahn = flow.get('fach') == 'Zahnmedizin'
    lines = []
    for number, hit in enumerate(hits, 1):
        for match in FACILITY.finditer(hit.excerpt):
            if (match['zahn'] == 'Zahng') != zahn:
                continue
            # Kur and Reha houses carry a name of their own („Linzerheim Bad Schallerbach“); ambulatory centres are
            # named after their town or Vienna district.
            if not zahn and match['ort'] != 'Wien' and not fold(match['ort']).startswith(fold(match['name'])):
                continue
            line = match.group(0).strip()
            if line not in [l for l, *_ in lines]:
                lines.append((line, f'Q{number}', match['plz'], fold(match['ort'])))
    name = place['name']
    found = 'ort'
    if name.startswith('Wien-') and name[5:] in VIENNA:
        plz = f'1{VIENNA.index(name[5:]) + 1:02d}0'
        chosen = [l for l in lines if l[2] == plz]
        if not chosen:
            chosen, found = [l for l in lines if l[3] == 'wien'], 'region'
    elif name in LAND.values() and name != 'Wien':
        towns = [fold(town) for town, land in LAND.items() if land == name and town != land]
        chosen = [l for l in lines if any(l[3].startswith(town) for town in towns)]
    else:
        chosen = [l for l in lines if l[3].startswith(fold(name))]
    claims = [AnswerClaim(text=line, quellen_id=sid, beleg=line) for line, sid, *_ in chosen[:MAX_FACILITIES]]
    return claims, found if claims else 'keine'


def rules(hits) -> list[AnswerClaim]:
    claims = []
    for pattern in RULES:
        for number, hit in enumerate(hits, 1):
            match = pattern.search(hit.excerpt)
            if match:
                claims.append(AnswerClaim(text=match.group(0), quellen_id=f'Q{number}', beleg=match.group(0)))
                break
    return claims


def with_found(answer: AnswerResponse, hits, claims, model) -> AnswerResponse:
    """The model's verified answer plus the verbatim facility and rule lines; those alone if the model found none."""
    if not claims:
        return answer
    from backend.assistant import normalize
    own = list(claims)
    if answer.status == 'belegt':
        known = [normalize(c.beleg) for c in own]
        own += [c for c in answer.aussagen if not any(normalize(c.beleg) in k or k in normalize(c.beleg) for k in known)]
    sources = {f'Q{i}': hit for i, hit in enumerate(hits, 1)}
    quellen = [AnswerSource(id=sid, **sources[sid].model_dump()) for sid in dict.fromkeys(c.quellen_id for c in own)]
    antwort = 'In den Unterlagen steht:\n\n' + '\n\n'.join(f'„{c.beleg}“ [{c.quellen_id}]' for c in own)
    return answer.model_copy(update={'status': 'belegt', 'antwort': antwort, 'quellen': quellen, 'aussagen': own,
                                     'modell': answer.modell or model})


def chosen_facility(flow: dict, hits) -> list[AnswerClaim]:
    """The address line of the chosen facility, quoted verbatim from the hits; nothing if no hit has it."""
    if not flow.get('einrichtung'):
        return []
    name = flow['einrichtung'].rsplit(', ', 1)[0]
    pattern = re.compile(rf'^Mein {re.escape(name)}\b[^\n]*', re.M)
    for number, hit in enumerate(hits, 1):
        match = pattern.search(hit.excerpt)
        if match:
            return [AnswerClaim(text=match.group(0).strip(), quellen_id=f'Q{number}', beleg=match.group(0).strip())]
    return []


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
        elif slot == 'ort' and flow.get('einrichtungen') and not flow.get('ort_frei'):
            frage, optionen = ('Bei welcher Einrichtung möchten Sie den Termin vorbereiten?',
                               [*[f['name'] for f in flow['einrichtungen']], OTHER_FACILITY])
            warum = 'Diese Einrichtungen standen gerade in den Belegen. Ich nehme sie in Ihren Plan auf.'
        elif slot == 'ort':
            known = None if flow.get('ort_frei') else (memory_place(memories) or flow.get('ort_vorschlag'))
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
        """The whole page of a search passage: the matching text may stand before or after the passage."""
        if hit.read.get('tool') != 'read_source_page':
            return hit
        # The passage's offset would read on from the middle of the page and miss the lines above it.
        arguments = {k: v for k, v in (hit.read.get('args') or {}).items() if k != 'offset'}
        outcome = await self.service().execute('read_source_page', arguments)
        content = outcome.payload.get('content') if outcome.status == 200 else None
        if not isinstance(content, str) or len(content) <= len(hit.excerpt) or len(content) > 8000:
            return hit
        return hit.model_copy(update={'excerpt': content})

    async def evidence(self, flow) -> list[EvidenceHit]:
        """Public sources only: rules for Vertrags-/Wahlärzte, health centres in the region, matching benefits."""
        if flow.get('art') == 'fall':
            return await self._collect(self.case_calls(flow))
        calls = [('search_knowledge', {'query': 'Ärztliche Hilfe freie Arztwahl Vertragsärztinnen Vertragsärzte '
                                                'Wahlärztinnen Wahlärzte e-card Überweisungsschein',
                                       'limit': 2, 'source_types': ['guide']})]
        if flow.get('ort'):
            place = flow['ort']
            # The address pages list each Bundesland under its heading („STEIERMARK Mein Gesundheitszentrum Graz …“).
            land = LAND.get(place['region'])
            query = f'{land.upper() + " " if land else ""}Mein {_centre(flow)} {place["name"]} Tel.'
            calls.append(('search_knowledge', {'query': query, 'limit': 3, 'source_types': ['guide']}))
        if flow.get('art') in ('facharzt', 'gesundheitszentrum'):
            calls.append(('search_knowledge', {'query': 'Meine Gesundheitszentren Fachrichtungen Wien Linz Klagenfurt Graz',
                                               'limit': 1, 'source_types': ['guide']}))
        if flow.get('art') == 'vorsorge':
            calls.insert(0, ('get_benefit', {'benefit_id': 'vorsorgeuntersuchung'}))
        if flow.get('art') == 'unklar' or flow.get('fach') == 'unklar':
            calls.append(('get_benefit', {'benefit_id': 'telefonische_gesundheitsberatung_1450'}))
        return await self._collect(calls)

    @staticmethod
    def case_calls(flow) -> list[tuple[str, dict]]:
        """The case's catalogue entry and the address line of the chosen facility or region."""
        calls = [('get_benefit', {'benefit_id': flow['fall']})]
        if flow.get('einrichtung') or flow.get('ort'):
            name = flow.get('einrichtung') or flow['ort']['name']
            land = LAND.get((flow.get('ort') or {}).get('region'))
            calls.append(('search_knowledge', {'query': f'{land.upper() + " " if land else ""}Mein {name} Tel.',
                                               'limit': 3, 'source_types': ['guide']}))
        return calls

    async def _collect(self, calls) -> list[EvidenceHit]:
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
        hits = await self.evidence(flow)
        if flow.get('art') == 'fall':
            return Search(question=search_question(flow), hits=hits, route=route_text(flow),
                          claims=chosen_facility(flow, hits),
                          follow_ups=['Was muss vor dem Termin erledigt sein?', 'Wo stehe ich?'])
        found, where = facilities(flow, hits)
        return Search(question=search_question(flow), hits=hits, route=route_text(flow, where),
                      claims=[*found, *rules(hits)], follow_ups=['Brauche ich eine Überweisung?', 'Was zahlt die Kasse beim Wahlarzt?',
                                  'Wann hilft die Gesundheitsberatung 1450?'])

    async def turn(self, principal, message, memories=(), plan=None, history=()) -> Turn:
        """One chat turn of the appointment flow; Turn() (no answer) if the message is not part of it.

        history: earlier turns of this chat ({'frage', 'antwort'}), for the active case's facility and place.
        """
        flow = self.store.appointment_flow(principal)
        if flow is None:
            booking = is_booking_request(message)
            booked = [s for s in (plan or {}).get('steps', []) if s['id'] == 'termin-vereinbaren']
            if booking and booked:
                title = 'Termin vereinbaren' if booked[0]['ref'].get('benefit_id') else 'Arzttermin vereinbaren'
                return Turn(self.reply(
                    'Einen Termin für Sie vereinbaren kann ich leider nicht: Ich habe keinen Zugang zu Terminkalendern '
                    'und kenne keine freien Termine. Bitte rufen Sie selbst bei der Ordination oder Einrichtung an. '
                    f'Im Plan finden Sie den Schritt „{title}“ mit einer Kalender-Erinnerung.'))
            # A bare „Termin“ during an active case is that case's appointment, not a new doctor search.
            case = plan_case(plan)
            text = fold(message)
            for_case = bool(case) and not re.search(DOCTOR, text) and parse_kind(text) == (None, None) and (
                booking or is_case_request(message))
            if not (booking or for_case or is_appointment_request(message)):
                return Turn()
            flow = {'art': None, 'fach': None, 'ort': None, 'ort_egal': False, 'zeit': None}
            if for_case:
                start_case(flow, case, history)
            absorb(flow, message)
            if next_slot(flow) is None:
                return Turn(await self.finish(principal, flow), 'fertig', flow)
            if flow.get('art') == 'fall':
                prefix = (('Einen Termin buchen kann ich nicht, aber ich bereite ihn mit Ihnen vor' if booking else
                           'Gern bereite ich den Termin mit Ihnen vor')
                          + f' – für {short_task(flow)}. ')
            else:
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
        other_place = asked == 'ort' and bool(re.search(r'anderer ort|andere einrichtung|woanders', text))
        named = [f for f in flow.get('einrichtungen') or () if asked == 'ort' and not flow.get('ort_frei')
                 and (text == fold(f['name']) or fold(f['name'].split(', ')[0]) in text)]
        if named:
            flow['einrichtung'] = named[0]['name']
            flow['ort'] = parse_place(fold(named[0]['ort'])) or _place(named[0]['ort'], named[0]['ort'])
        elif other_place:
            flow['ort_frei'] = True
        elif asked == 'ort' and not flow.get('ort_frei') and re.match(r'^ja\b', text):
            flow['ort'] = memory_place(memories) or flow.get('ort_vorschlag')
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
