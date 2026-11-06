"""„Ich möchte einen Arzttermin“ becomes a concrete task: kind, place, time, sources, plan step (Use Case §3.3)."""
import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.appointment import (AppointmentChat, absorb, chosen_facility, facilities, free_place, is_appointment_request,
    is_booking_request, is_case_request, memory_place, named_facilities, plan_case, route_text, rules, search_question,
    with_found)
from backend.assistant import unknown
from backend.models import AnswerClaim, AnswerResponse, AnswerSource, EvidenceHit
from backend.main import create_app
from backend.plan import appointment_progress, empty_plan, with_artifacts
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, start


def new_flow(message=''):
    flow = {'art': None, 'fach': None, 'ort': None, 'ort_egal': False, 'zeit': None}
    absorb(flow, message)
    return flow


@pytest.mark.parametrize('message', [
    'Ich möchte einen Arzttermin.', 'Ich brauche einen Termin beim Hautarzt in Wien Favoriten, am besten nachmittags.',
    'Wo finde ich Kassenärzte in meiner Nähe?', 'Ich suche einen Augenarzt', 'Termin für die Vorsorgeuntersuchung',
    'Ich brauche einen Termin bei der Frauenärztin',
    # Short but complete doctor searches (QA r2 c02/c03/c14): kind of doctor plus place, time or a search word.
    'Hausärztin Graz vormittags', 'Hautarzt in Favoriten nachmittags', 'Hautarzt Wien', 'Hausarzt finden',
    'Augenarzt suchen', 'Wo gibt es einen Augenarzt in Linz?', 'Zahnarzt Wien nachmittags'])
def test_appointment_wishes_start_the_flow(message):
    assert is_appointment_request(message)


@pytest.mark.parametrize('message', [
    'Brauche ich eine Überweisung zum Hautarzt?', 'Was zahlt die Kasse beim Wahlarzt?', 'Wie beantrage ich Pflegegeld?',
    'Ich möchte keinen Arzttermin', 'Wie finde ich heraus, ob mein Arzt einen Kassenvertrag hat?',
    'Soll ich Metformin absetzen?', 'Wann hat der Arzt Ordination?',
    # Questions about doctors stay questions, even with a kind of doctor and a place.
    'Zahlt die Kasse den Hautarzt?', 'Was kostet ein Hautarzt in Wien?', 'Hautarzt',
    'Brauche ich in Wien eine Überweisung zum Hautarzt?', 'Hat der Hautarzt in Wien einen Kassenvertrag?',
    'Gesundheitszentrum Graz Öffnungszeiten', 'Pensionsvorsorge Wien'])
def test_questions_about_doctors_are_normal_questions(message):
    assert not is_appointment_request(message)


def test_details_in_one_message_are_all_taken():
    flow = new_flow('Ich brauche einen Termin beim Hautarzt in Wien Favoriten, am besten nachmittags.')
    assert flow['art'] == 'facharzt' and flow['fach'] == 'Hautärztin/Hautarzt'
    assert flow['ort'] == {'name': 'Wien-Favoriten', 'region': 'Wien'} and flow['zeit'] == 'nachmittags'
    assert new_flow('Termin im 10. Bezirk')['ort']['name'] == 'Wien-Favoriten'
    assert new_flow('Am liebsten vormittags.')['zeit'] == 'vormittags'
    assert new_flow('Ich wohne in Wiener Neustadt')['ort']['name'] == 'Wiener Neustadt'
    # "Egal wo" answers the place, not the time.
    flow = new_flow()
    absorb(flow, 'Egal wo', asked='ort')
    assert flow['ort_egal'] and flow['zeit'] is None


def test_place_free_text_never_keeps_an_address():
    assert free_place('in Mürzzuschlag') == {'name': 'Mürzzuschlag', 'region': 'Mürzzuschlag'}
    assert free_place('Hauptstraße 5') is None and free_place('Musterweg') is None
    assert free_place('Wo gibt es einen Arzt?') is None
    assert memory_place([{'id': 1, 'text': 'Wohnt in Graz'}])['name'] == 'Graz'
    assert memory_place([{'id': 1, 'text': 'Mutter Anna braucht Hilfe'}]) is None


def test_route_is_honest_and_the_search_question_is_concrete():
    flow = new_flow('Termin beim Hautarzt in Graz vormittags')
    text = route_text(flow)
    assert 'buchen kann ich nicht' in text and 'freie Termine' in text and 'am Vormittag' in text
    assert 'Überweisung' in text and 'Erinnerung in den Kalender' in text
    assert search_question(flow).startswith('Wo bekomme ich in Graz einen Arzttermin bei einer Fachärztin')
    unsure = new_flow()
    absorb(unsure, 'Das weiß ich nicht', asked='art')
    assert unsure['art'] == 'unklar' and '1450' in route_text(unsure)


def test_plan_steps_end_in_an_open_step_with_calendar_reminder():
    flow = new_flow('Ich möchte einen Arzttermin')
    flow['frage'] = 'art'
    asking = appointment_progress(empty_plan(), 'fragen', flow)
    assert [(s['id'], s['kind'], s['status']) for s in asking['steps']] == [
        ('termin-art', 'klaeren', 'in_progress'), ('termin-ort-zeit', 'klaeren', 'open'),
        ('termin-vereinbaren', 'erledigen', 'open')]
    done = new_flow('Termin beim Hautarzt in Wien Favoriten nachmittags')
    final = appointment_progress(asking, 'fertig', done)
    by_id = {s['id']: s for s in final['steps']}
    assert by_id['termin-art']['status'] == 'done' and 'Hautärztin/Hautarzt' in by_id['termin-art']['summary']
    assert by_id['termin-ort-zeit']['summary'] == 'Wien-Favoriten, nachmittags.'
    book = by_id['termin-vereinbaren']
    assert book['status'] == 'open' and book['title'] == 'Arzttermin vereinbaren (Hautärztin/Hautarzt, Wien-Favoriten, nachmittags)'
    assert 'Erinnerung im Kalender' in book['summary'] and 'selbst' in book['summary']
    assert len(final['steps']) == 3  # updated, not duplicated
    cancelled = appointment_progress(asking, 'abgebrochen')
    assert {s['status'] for s in cancelled['steps']} == {'skipped'}
    assert with_artifacts(final, None)['steps'][2]['artifacts'] == []


class _Store:
    def __init__(self):
        self.flow = None

    def appointment_flow(self, principal):
        return self.flow

    def save_appointment_flow(self, principal, flow):
        self.flow = flow


class _Settings:
    openai_model = 'gpt-test'


class _Assistant:
    settings = _Settings()


def test_a_remembered_place_is_offered_as_near_home():
    asyncio.run(_remembered_place())


async def _remembered_place():
    store = _Store()
    chat = AppointmentChat(_Assistant(), lambda: store, lambda: None)
    memories = [{'id': 1, 'text': 'Wohnt in Graz'}]
    first = await chat.turn('p', 'Ich brauche einen Termin bei der Hausärztin', memories)
    assert first.answer.rueckfrage.frage == 'Soll der Termin in Ihrer Nähe sein – also in Graz?'
    assert first.answer.rueckfrage.optionen[0] == 'Ja, in Graz'
    second = await chat.turn('p', 'Ja', memories)
    assert store.flow['ort']['name'] == 'Graz' and second.answer.rueckfrage.frage.startswith('Welche Zeiten')
    # A new question leaves the flow; the normal chat answers it.
    left = await chat.turn('p', 'Was kostet die Rezeptgebühr?', memories)
    assert left.answer is None and store.flow is None


def _streaming(text):
    chunks = [{'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


def _client(monkeypatch, tmp_path, executor, *, evidence=True):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        if body.get('stream'):
            return _streaming('Sie können sich an die ÖGK wenden [Q1].')
        name = body['response_format']['json_schema']['name']
        if name in ('lotse_plan', 'lotse_schritte'):
            raise AssertionError(f'the appointment flow needs no {name} call')
        if not evidence:
            return response({'weiss_ich_nicht': True, 'aussagen': []})
        # The search passage was expanded to its whole page (read_source_page), so this quote is found.
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1',
                         'beleg': 'Medizinische Maßnahmen der Rehabilitation'}]})

    client = TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle)), base_url='https://testserver')
    return client, calls


def _turn(client, headers, text):
    events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
    return next(e['data'] for e in events if e['event'] == 'result')


def test_u04_arzttermin_becomes_a_concrete_task(monkeypatch, tmp_path):
    executor = FixtureExecutor()
    client, calls = _client(monkeypatch, tmp_path, executor)
    with client:
        headers = start(client)
        first = _turn(client, headers, 'Ich möchte einen Arzttermin.')
        assert first['status'] == 'rueckfrage' and first['rueckfrage']['frage'] == 'Worum geht es bei dem Termin?'
        assert 'nicht nach Beschwerden' in first['rueckfrage']['warum']
        assert 'Fachärztin/Facharzt' in first['rueckfrage']['optionen']
        assert calls == []  # deterministic questions, no model call
        fach = _turn(client, headers, 'Fachärztin/Facharzt')
        assert fach['rueckfrage']['frage'] == 'Zu welcher Fachrichtung möchten Sie?'
        near = _turn(client, headers, 'Hautärztin/Hautarzt')
        assert near['rueckfrage']['frage'].startswith('Soll der Termin möglichst in Ihrer Nähe sein?')
        when = _turn(client, headers, 'Ich wohne in Graz.')
        assert when['rueckfrage']['frage'] == 'Welche Zeiten passen Ihnen – vormittags oder nachmittags?'
        plan = client.get('/api/v1/chat/plan').json()
        assert [s['status'] for s in plan['steps']] == ['done', 'in_progress', 'open']

        result = _turn(client, headers, 'Am liebsten vormittags.')
        assert result['status'] == 'belegt' and result['quellen']
        assert 'buchen kann ich nicht' in result['wegweiser'] and 'am Vormittag' in result['wegweiser']
        assert result['erklaerung']['text'] == 'Sie können sich an die ÖGK wenden [Q1].'
        assert 'Brauche ich eine Überweisung?' in result['vorschlaege']
        assert result['aussagen'][0]['beleg'] == 'Medizinische Maßnahmen der Rehabilitation'
        assert any(name == 'read_source_page' for name, _, _ in executor.calls)
        searches = [args for name, args, _ in executor.calls if name == 'search_knowledge']
        assert any('Graz' in a['query'] and a['source_types'] == ['guide'] for a in searches)
        assert any('Wahlärzte' in a['query'] for a in searches)
        plan = client.get('/api/v1/chat/plan').json()
        book = plan['steps'][-1]
        assert book['kind'] == 'erledigen' and book['status'] == 'open'
        assert book['title'] == 'Arzttermin vereinbaren (Hautärztin/Hautarzt, Graz, vormittags)'

        count = len(calls)
        booking = _turn(client, headers, 'Kannst du den Termin für mich vereinbaren?')
        assert booking['status'] == 'direkt' and 'kann ich leider nicht' in booking['antwort']
        assert len(calls) == count


def test_u19_everything_in_one_message_searches_at_once(monkeypatch, tmp_path):
    executor = FixtureExecutor()
    client, _ = _client(monkeypatch, tmp_path, executor, evidence=False)
    with client:
        headers = start(client)
        result = _turn(client, headers, 'Ich brauche einen Termin beim Hautarzt in Wien Favoriten, am besten '
                                        'nachmittags. Kannst du mir einen suchen?')
        # Without matching quotes: the honest task, never only "Das weiß ich nicht".
        assert result['status'] == 'direkt' and 'Das weiß ich nicht' not in result['antwort']
        assert 'Wien-Favoriten' in result['antwort'] and 'am Nachmittag' in result['antwort']
        assert any(name == 'search_knowledge' and 'Wien' in args['query'] for name, args, _ in executor.calls)


def test_booking_request_and_cancel(monkeypatch, tmp_path):
    client, calls = _client(monkeypatch, tmp_path, FixtureExecutor())
    with client:
        headers = start(client)
        first = _turn(client, headers, 'Kannst du bitte einen Arzttermin für mich vereinbaren?')
        assert first['rueckfrage']['frage'].startswith('Einen Termin buchen kann ich nicht')
        assert is_booking_request('Kannst du den Termin für mich buchen?')
        stopped = _turn(client, headers, 'Abbrechen')
        assert stopped['status'] == 'direkt' and 'Terminsuche beendet' in stopped['antwort']
        assert {s['status'] for s in client.get('/api/v1/chat/plan').json()['steps']} == {'skipped'}
        assert calls == []


ADDRESSES = """WIEN
Mein Zahngesundheitszentrum Innere Stadt 1010 Wien, Renngasse 15 Tel. +43 5 0766-1140400
Kundenservice Leopoldstadt 1020 Wien, Lassallestraße 9b Tel. +43 5 0766-118000
Mein Gesundheitszentrum Landstraße 1030 Wien, Strohgasse 28 Tel. +43 5 0766-1140300
Mein Gesundheitszentrum für Physikalische Medizin Neubau 1070 Wien, Andreasgasse 3 Tel. +43 5 0766-1115070
Mein Gesundheitszentrum Favoriten 1100 Wien, Wienerbergstraße 13 Tel. +43 5 0766-111722
Mein Zahngesundheitszentrum Favoriten 1100 Wien, Wienerbergstraße 13 Tel. +43 5 0766-114291
OBERÖSTERREICH
Mein Gesundheitszentrum Linz 4020 Linz, Garnisonstraße 1a Tel. +43 5 0766-14103141
Mein Gesundheitszentrum Linzerheim Bad Schallerbach 4701 Bad Schallerbach, Grieskirchner Straße 6 Tel. +43 5 0766-14425500
STEIERMARK
Mein Gesundheitszentrum Graz 8010 Graz, Friedrichgasse 18 Tel. +43 5 0766-158901"""
RULE_PAGE = ('Ärztliche Hilfe\nIm Erkrankungsfall haben Sie grundsätzlich freie Arztwahl. Ärztliche Hilfe können Sie durch '
             'Vertragsärztinnen und Vertragsärzte oder Wahlärztinnen und Wahlärzte in Anspruch nehmen.\nDie '
             'Gesundheitseinrichtungen der ÖGK stehen Versicherten aller Kassen zur Verfügung.')


def _hit(text, page):
    return EvidenceHit(title='ÖGK Serviceratgeber', excerpt=text, citation=f'Testquelle, S. {page}',
                       read={'tool': 'read_source_page', 'args': {'source_id': 'x', 'page': page}})


HITS = [_hit(RULE_PAGE, 1), _hit(ADDRESSES, 2)]


def _found(message):
    claims, where = facilities(new_flow(message), HITS)
    return [c.beleg.split(' 1')[0].split(' 4')[0].split(' 8')[0] for c in claims], where, claims


def test_health_centres_of_the_place_are_quoted_verbatim():
    names, where, claims = _found('Hautarzt in Favoriten nachmittags')
    assert names == ['Mein Gesundheitszentrum Favoriten'] and where == 'ort'
    assert claims[0].quellen_id == 'Q2' and claims[0].beleg in ADDRESSES and claims[0].text == claims[0].beleg
    # A district without a centre: the centres elsewhere in Vienna, said as such.
    names, where, _ = _found('Hautarzt Penzing')
    assert names == ['Mein Gesundheitszentrum Landstraße', 'Mein Gesundheitszentrum Favoriten'] and where == 'region'
    assert _found('Zahnarzt Favoriten')[0] == ['Mein Zahngesundheitszentrum Favoriten']
    assert _found('Hausärztin Graz vormittags')[0] == ['Mein Gesundheitszentrum Graz']
    # A Kur house („Linzerheim Bad Schallerbach“) is no place for a doctor's appointment.
    assert _found('Augenarzt Oberösterreich')[0] == ['Mein Gesundheitszentrum Linz']
    assert _found('Hausarzt Innsbruck')[:2] == ([], 'keine')
    assert facilities(new_flow('Hautarzt'), HITS) == ([], None)
    assert [c.quellen_id for c in rules(HITS)] == ['Q1', 'Q1']
    assert rules([_hit(ADDRESSES, 2)]) == []


def test_route_says_what_the_sources_name_for_the_place():
    flow = new_flow('Hautarzt in Favoriten nachmittags')
    assert 'Gesundheitszentrum der ÖGK in Wien-Favoriten' in route_text(flow, 'ort')
    assert 'telefonisch nach' in route_text(flow, 'ort') and 'buchen kann ich nicht' in route_text(flow, 'ort')
    assert 'Für Wien-Penzing selbst finde ich' in route_text(new_flow('Hautarzt Penzing'), 'region')
    none = route_text(new_flow('Hausarzt Innsbruck'), 'keine')
    assert 'Für Innsbruck habe ich in meinen Quellen keine Einrichtung' in none and 'nicht nennen' in none
    assert route_text(flow) == route_text(flow, None) and 'Gesundheitszentrum' not in route_text(flow)


def test_found_lines_make_the_answer_verified_with_or_without_the_model():
    claims = [*facilities(new_flow('Hautarzt in Favoriten'), HITS)[0], *rules(HITS)]
    alone = with_found(unknown(), HITS, claims, 'gpt-test')
    assert alone.status == 'belegt' and alone.modell == 'gpt-test'
    assert [q.id for q in alone.quellen] == ['Q2', 'Q1'] and len(alone.aussagen) == 3
    assert alone.antwort.startswith('In den Unterlagen steht:') and '[Q2]' in alone.antwort
    model = AnswerResponse(status='belegt', antwort='x', quellen=[AnswerSource(id='Q1', **HITS[0].model_dump())],
        aussagen=[AnswerClaim(text='a', quellen_id='Q1', beleg='Im Erkrankungsfall haben Sie grundsätzlich freie Arztwahl.'),
                  AnswerClaim(text='b', quellen_id='Q2', beleg='Kundenservice Leopoldstadt 1020 Wien')], modell='m')
    merged = with_found(model, HITS, claims, 'gpt-test')
    # The model's quote inside a found rule is not repeated; its other quotes stay.
    assert [c.beleg for c in merged.aussagen][-1] == 'Kundenservice Leopoldstadt 1020 Wien' and len(merged.aussagen) == 4
    assert merged.modell == 'm' and [q.id for q in merged.quellen] == ['Q2', 'Q1']
    assert with_found(unknown(), HITS, [], 'gpt-test').status == 'nicht_belegt'


class _AddressExecutor(FixtureExecutor):
    """Search passages from the middle of the address page; the whole page holds the health centres."""
    def __call__(self, name, arguments, *, account_id=None):
        result = super().__call__(name, arguments, account_id=account_id)
        if name == 'search_knowledge' and result['results']:
            passage = result['results'][0]
            text = ADDRESSES[500:] if 'Gesundheitszentrum' in arguments['query'] else RULE_PAGE[:40]
            passage['read']['args']['offset'] = 500
            passage.update(content=text, offset=500, total_chars=500 + len(text) + 1, next_offset=500 + len(text),
                           content_complete=False)
        if name == 'read_source_page':
            text = RULE_PAGE + '\n' + ADDRESSES if 'offset' not in arguments else ADDRESSES[arguments['offset']:]
            result.update(content=text, offset=0, next_offset=None, total_chars=len(text), content_complete=True)
        return result


def test_r2_short_complete_request_searches_and_names_the_health_centre(monkeypatch, tmp_path):
    executor = _AddressExecutor()
    client, calls = _client(monkeypatch, tmp_path, executor, evidence=False)
    with client:
        headers = start(client)
        # No planner call (the handler fails on lotse_plan), no false either/or: all three details are taken.
        result = _turn(client, headers, 'Hausärztin Graz vormittags')
        assert result['status'] == 'belegt'
        belege = [a['beleg'] for a in result['aussagen']]
        assert 'Mein Gesundheitszentrum Graz 8010 Graz, Friedrichgasse 18 Tel. +43 5 0766-158901' in belege
        assert any('freie Arztwahl' in b for b in belege)
        assert 'Gesundheitszentrum der ÖGK in Graz' in result['wegweiser']
        assert 'buchen kann ich nicht' in result['wegweiser'] and 'am Vormittag' in result['wegweiser']
        # The whole page is read, not from the passage's offset on.
        reads = [args for name, args, _ in executor.calls if name == 'read_source_page']
        assert reads and all('offset' not in args for args in reads)
        plan = client.get('/api/v1/chat/plan').json()
        assert plan['steps'][-1]['title'] == 'Arzttermin vereinbaren (Hausärztin/Hausarzt, Graz, vormittags)'

        # Only kind and place: the flow asks the missing time, never symptoms.
        second = _turn(client, headers, 'Hautarzt Wien')
        assert second['status'] == 'rueckfrage'
        assert second['rueckfrage']['frage'] == 'Welche Zeiten passen Ihnen – vormittags oder nachmittags?'


def test_r2_no_regional_data_is_said_plainly(monkeypatch, tmp_path):
    client, _ = _client(monkeypatch, tmp_path, FixtureExecutor(), evidence=False)
    with client:
        headers = start(client)
        result = _turn(client, headers, 'Hausarzt in Innsbruck nachmittags')
        assert result['status'] == 'direkt' and result['quellen'] == []
        assert 'Für Innsbruck habe ich in meinen Quellen keine Einrichtung' in result['antwort']
        assert 'Tel.' not in result['antwort']


# QA r2 usecase2 U5 (03-spital): ambulante Reha → zuständige Stelle → Antrag → Unterlagen → Einrichtungen, then
# „Ich kann nur nachmittags. Kannst du einen Termin vorbereiten oder buchen?“ asked for Hausarzt/Facharzt/Vorsorge.
REHA = 'medizinische_rehabilitation'
REHA_PLAN = {'version': 5, 'active': REHA, 'steps': [
    {'id': f'leistung:{REHA}', 'kind': 'leistung', 'title': 'Medizinische Rehabilitation', 'status': 'in_progress',
     'summary': '', 'ref': {'benefit_id': REHA}, 'source': 'catalog'},
    {'id': f'unterlagen:{REHA}', 'kind': 'unterlagen', 'title': 'Unterlagen sammeln', 'status': 'open', 'summary': '',
     'ref': {'benefit_id': REHA}, 'source': 'catalog'},
    {'id': 'antrag:sv_reha_kur_antrag', 'kind': 'antrag', 'title': 'Antrag ausfüllen', 'status': 'open', 'summary': '',
     'ref': {'benefit_id': REHA, 'form_id': 'sv_reha_kur_antrag'}, 'source': 'catalog'}]}
NEUBAU = 'Mein Gesundheitszentrum für Physikalische Medizin Neubau 1070 Wien, Andreasgasse 3 Tel. +43 5 0766-1115070'
PETERHOF = ('Mein Peterhof, Baden\n• Stationäre Rehabilitation Bewegungs- und\nStützapparat sowie Rheumatologie\n'
            '• Ambulante Rehabilitation: Bewegungs- und\nStützapparat sowie Rheumatologie')
REHA_HISTORY = [
    {'frage': 'Ich bin 64, ÖGK-versichert in Wien. Im Entlassungsbrief steht: ambulante Rehabilitation empfohlen.',
     'antwort': {'status': 'belegt', 'aussagen': []}},
    {'frage': 'Welche geeignete Reha-Einrichtung in Wien kann ich kontaktieren?',
     'antwort': {'status': 'belegt', 'aussagen': [{'text': 'a', 'quellen_id': 'Q8', 'beleg': NEUBAU},
                                                  {'text': 'b', 'quellen_id': 'Q9', 'beleg': PETERHOF}]}}]
U5 = 'Ich kann nur nachmittags. Kannst du einen Termin vorbereiten oder buchen?'


@pytest.mark.parametrize('message', [U5, 'Ich brauche einen Termin dafür', 'Kannst du den Termin vereinbaren?'])
def test_u5_a_bare_termin_during_a_case_is_that_cases_appointment(message):
    assert is_booking_request(message) or is_case_request(message)


@pytest.mark.parametrize('message', ['Was muss ich vor dem Termin vorbereiten?', 'Wann ist der Termin?',
                                     'Ich möchte keinen Termin', 'Ich brauche einen Termin beim Hautarzt'])
def test_u5_questions_about_a_termin_start_no_case_appointment(message):
    assert not is_case_request(message)


def test_u5_case_and_named_facilities_are_read_from_plan_and_last_answer():
    assert plan_case(REHA_PLAN) == {'id': REHA, 'name': 'Medizinische Rehabilitation'}
    assert plan_case({'version': 1, 'steps': []}) is None
    assert named_facilities(REHA_HISTORY) == [
        {'name': 'Gesundheitszentrum für Physikalische Medizin Neubau, Wien', 'ort': 'Wien'},
        {'name': 'Peterhof, Baden', 'ort': 'Baden'}]
    assert named_facilities(REHA_HISTORY[:1]) == [] and named_facilities([]) == []


def _reha_chat(hits=()):
    store = _Store()
    chat = AppointmentChat(_Assistant(), lambda: store, lambda: None)

    async def evidence(flow):
        chat.searched = flow
        return list(hits)
    chat.evidence = evidence
    return store, chat


def test_u5_reha_appointment_keeps_case_and_time_and_offers_the_named_facilities():
    asyncio.run(_reha_appointment())


async def _reha_appointment():
    store, chat = _reha_chat([_hit(ADDRESSES, 2)])
    first = await chat.turn('p', U5, [], REHA_PLAN, REHA_HISTORY)
    question = first.answer.rueckfrage
    # The honest no-booking note stays; the case and the time preference are taken over, not asked again.
    assert question.frage == ('Einen Termin buchen kann ich nicht, aber ich bereite ihn mit Ihnen vor – für Medizinische '
                              'Rehabilitation, nachmittags. Bei welcher Einrichtung möchten Sie den Termin vorbereiten?')
    assert question.optionen == ['Gesundheitszentrum für Physikalische Medizin Neubau, Wien', 'Peterhof, Baden',
                                 'Andere Einrichtung']
    assert not {'Hausärztin/Hausarzt', 'Fachärztin/Facharzt'} & set(question.optionen)
    assert store.flow['zeit'] == 'nachmittags' and store.flow['fall'] == REHA

    # The plan: no generic „Art des Arzttermins“ step; the appointment steps belong to the Reha case.
    asking = appointment_progress(REHA_PLAN, first.stage, first.flow)
    added = [s for s in asking['steps'] if s['id'].startswith('termin-')]
    assert [(s['id'], s['title'], s['ref']) for s in added] == [
        ('termin-ort-zeit', 'Ort und Uhrzeit klären', {'benefit_id': REHA}),
        ('termin-vereinbaren', 'Termin vereinbaren', {'benefit_id': REHA})]
    assert added[0]['summary'] == 'Nachmittags.' and asking['active'] == REHA

    done = await chat.turn('p', 'Peterhof, Baden', [], asking, REHA_HISTORY)
    assert done.stage == 'fertig' and store.flow is None
    search = done.answer
    assert search.question == ('Wie bekomme ich bei Peterhof, Baden einen Termin für Medizinische Rehabilitation, und '
                               'was muss vorher erledigt sein?')
    assert search.route.startswith('Ihr Auftrag: Termin – Medizinische Rehabilitation, Peterhof, Baden, nachmittags.')
    assert 'buchen kann ich nicht' in search.route and 'am Nachmittag' in search.route
    assert 'Ordination' not in search.route and 'Überweisung' not in search.route
    assert search.claims == []  # the Peterhof address is not in these hits: nothing is invented
    final = appointment_progress(asking, done.stage, done.flow)
    book = next(s for s in final['steps'] if s['id'] == 'termin-vereinbaren')
    assert book['title'] == 'Termin vereinbaren (Peterhof, Baden, nachmittags)'
    assert book['ref'] == {'benefit_id': REHA} and book['status'] == 'open'
    assert not any(s['id'] == 'termin-art' for s in final['steps'])


def test_u5_case_calls_and_verbatim_facility_line():
    flow = {'art': 'fall', 'fall': REHA, 'fall_name': 'Medizinische Rehabilitation',
            'einrichtung': 'Gesundheitszentrum für Physikalische Medizin Neubau, Wien',
            'ort': {'name': 'Wien', 'region': 'Wien'}, 'zeit': 'nachmittags'}
    calls = AppointmentChat.case_calls(flow)
    assert calls[0] == ('get_benefit', {'benefit_id': REHA})
    assert calls[1][1]['query'] == 'WIEN Mein Gesundheitszentrum für Physikalische Medizin Neubau, Wien Tel.'
    assert [c.beleg for c in chosen_facility(flow, [_hit(RULE_PAGE, 1), _hit(ADDRESSES, 2)])] == [NEUBAU]


def test_u5_without_named_facilities_the_place_of_the_chat_is_offered():
    asyncio.run(_reha_place())


async def _reha_place():
    store, chat = _reha_chat()
    first = await chat.turn('p', 'Ich brauche einen Termin dafür', [], REHA_PLAN, REHA_HISTORY[:1])
    assert first.answer.rueckfrage.frage == ('Gern bereite ich den Termin mit Ihnen vor – für Medizinische '
                                             'Rehabilitation. Soll der Termin in Ihrer Nähe sein – also in Wien?')
    second = await chat.turn('p', 'Ja, in Wien', [], REHA_PLAN, REHA_HISTORY[:1])
    assert store.flow['ort']['name'] == 'Wien' and second.answer.rueckfrage.frage.startswith('Welche Zeiten')


def test_u5_a_named_doctor_still_starts_the_doctor_search():
    asyncio.run(_reha_doctor())


async def _reha_doctor():
    store, chat = _reha_chat()
    first = await chat.turn('p', 'Ich brauche einen Termin beim Hautarzt', [], REHA_PLAN, REHA_HISTORY)
    assert store.flow['art'] == 'facharzt' and 'fall' not in store.flow
    assert first.answer.rueckfrage.frage.startswith('Soll der Termin möglichst in Ihrer Nähe sein?')
    # Without a case the bare wish is no appointment request at all.
    _, plain = _reha_chat()
    assert (await plain.turn('p', 'Ich brauche einen Termin dafür', [], None, REHA_HISTORY)).answer is None
    assert 'Ordination' not in appointment_progress(REHA_PLAN, 'fertig', {
        'art': 'fall', 'fall': REHA, 'fall_name': 'Medizinische Rehabilitation', 'ort_egal': True, 'zeit': 'egal'}
        )['steps'][-1]['summary']
