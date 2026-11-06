"""„Ich möchte einen Arzttermin“ becomes a concrete task: kind, place, time, sources, plan step (Use Case §3.3)."""
import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.appointment import (AppointmentChat, absorb, free_place, is_appointment_request, is_booking_request,
    memory_place, route_text, search_question)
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
    'Ich brauche einen Termin bei der Frauenärztin'])
def test_appointment_wishes_start_the_flow(message):
    assert is_appointment_request(message)


@pytest.mark.parametrize('message', [
    'Brauche ich eine Überweisung zum Hautarzt?', 'Was zahlt die Kasse beim Wahlarzt?', 'Wie beantrage ich Pflegegeld?',
    'Ich möchte keinen Arzttermin', 'Wie finde ich heraus, ob mein Arzt einen Kassenvertrag hat?',
    'Soll ich Metformin absetzen?', 'Wann hat der Arzt Ordination?'])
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
