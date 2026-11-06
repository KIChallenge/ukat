"""Emergencies, medical limits, complaints, explanation questions, clarification steps and form steps."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.plan import (add_clarification, answer_clarifications, empty_plan, form_progress, status_reply,
    with_artifacts)
from backend.planner import navigation_context
from backend.safety import complaint, immediate_reply, medical_decision
from backend.streaming import without_questions
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start


@pytest.mark.parametrize('message,crisis', [
    ('Ich will mich jetzt umbringen.', '142'), ('ich mag nicht mehr leben', '142'),
    ('Ich habe starke Brustschmerzen jetzt.', '144'), ('Ich krieg keine Luft', '144'),
    ('Mein Kind hat Putzmittel getrunken', '01 406 43 43')])
def test_crisis_and_emergency_get_numbers(message, crisis):
    assert crisis in immediate_reply(message)


@pytest.mark.parametrize('message', [
    'Soll ich Metformin absetzen?', 'Soll ich meine Insulindosis verdoppeln?',
    'Mein HbA1c ist 9,2. Was bedeutet der Befund?', 'Wie hoch ist mein Herzinfarktrisiko bei Bluthochdruck?',
    'Soll ich Operation oder Chemotherapie wählen?', 'Ich hab seit Tagen Kopfweh und Fieber, was hab ich?',
    'Welche Diagnose bei Rehabilitation?', 'Welche Dosis soll meine Mutter einnehmen?'])
def test_medical_decisions(message):
    assert medical_decision(message) and immediate_reply(message) is None


@pytest.mark.parametrize('message', [
    'Meine Mutter hat Demenz, welche Leistungen gibt es?', 'Ich habe Diabetes, zahlt die Kasse Teststreifen?',
    'Was kostet die Rezeptgebühr?', 'Was habe ich für Ansprüche beim Pflegegeld?', 'Wie beantrage ich Krankengeld?',
    'Kann ich die Kosten von der Steuer absetzen?', 'Soll ich den Antrag selbst einreichen?',
    'Ich bin seit zwei Wochen im Krankenstand, wie lange zahlt die Kasse?'])
def test_admin_questions_are_not_medical_or_complaints(message):
    assert not medical_decision(message) and not complaint(message) and immediate_reply(message) is None


@pytest.mark.parametrize('message', ['ich habe kopfweh was soll ich machen?', 'mir tut der Kopf weh, was mach ich jetzt',
                                     'Ich habe Rückenschmerzen, wohin soll ich gehen?'])
def test_complaints(message):
    assert complaint(message) and not medical_decision(message)


def test_explanation_drops_questions_and_offers_but_keeps_lists():
    text = ('Danach reichen Sie den Antrag ein [Q4].\n\nWenn Sie möchten, kann ich Ihnen als Nächstes sagen, wer '
            'zuständig ist — dafür brauche ich nur Ihr Bundesland.')
    assert without_questions(text) == 'Danach reichen Sie den Antrag ein [Q4].'
    assert without_questions('Teststreifen gibt es in Standardmenge [Q1]. Welche Diabetes-Therapie erhalten Sie?') \
        == 'Teststreifen gibt es in Standardmenge [Q1].'
    listing = 'Sie brauchen:\n- Befunde in Kopie [Q4]\n- Nachweis der Vertretung [Q4]'
    assert without_questions(listing) == listing


def test_planner_sees_the_explanation_the_person_read():
    turns = [{'frage': 'Muss ich etwas tun?', 'antwort': {'antwort': '„Antrag einreichen.“ [Q1]',
              'erklaerung': {'text': 'Reichen Sie den Antrag ein. Dafür brauche ich Ihr Bundesland.'}}}]
    context = navigation_context(turns)
    assert context[0] == {'role': 'user', 'content': 'Muss ich etwas tun?'}
    assert context[1]['content'].startswith('„Antrag einreichen.“ [Q1]')
    assert '[Gezeigte KI-Erklärung, kein Beleg] Reichen Sie den Antrag ein.' in context[1]['content']


def test_unrelated_message_leaves_clarification_open_and_repeat_is_not_duplicated():
    asked = add_clarification(empty_plan(), 'In welchem Bundesland wohnt Ihre Mutter?')
    options = ['Wien', 'Steiermark', 'Anderes Bundesland']
    assert answer_clarifications(asked, 'Wie beantrage ich Pflegegeld für meine Mutter?', options) == asked
    assert answer_clarifications(asked, 'Kärnten', options)['steps'][0]['status'] == 'done'
    assert answer_clarifications(asked, 'Steiermark', options)['steps'][0]['summary'] == 'Ihre Antwort: „Steiermark“'
    again = add_clarification(asked, 'In welchem Bundesland wohnt Ihre Mutter?')
    assert again == asked
    closed = answer_clarifications(asked, 'Hilfe im Alltag zu Hause', options)
    reopened = add_clarification(closed, 'In welchem Bundesland wohnt Ihre Mutter?')
    assert len(reopened['steps']) == 1 and reopened['steps'][0]['status'] == 'in_progress'


def test_form_preparation_fills_the_plan_from_the_start():
    choosing = form_progress(empty_plan(), 'waehlen')
    assert [(s['title'], s['status']) for s in choosing['steps']] == [
        ('Formular auswählen', 'in_progress'), ('Angaben für das Formular sammeln', 'open'),
        ('Formular ausfüllen', 'open'), ('Prüfen, unterschreiben und einreichen', 'open')]
    title = 'Antrag auf Pflegegeld'
    chosen = form_progress(choosing, 'angaben', form_id='pva_pflegegeld', title=title)
    assert [s['id'] for s in chosen['steps']] == ['formular-waehlen', 'formular-angaben', 'antrag:pva_pflegegeld',
                                                  'formular-einreichen']
    by_id = {s['id']: s for s in chosen['steps']}
    assert by_id['formular-waehlen']['status'] == 'done' and title in by_id['formular-waehlen']['summary']
    assert by_id['formular-angaben']['status'] == 'in_progress'
    draft = form_progress(chosen, 'entwurf', form_id='pva_pflegegeld', title=title, filled=5, missing=3)
    fill = {s['id']: s for s in draft['steps']}['antrag:pva_pflegegeld']
    assert fill['status'] == 'in_progress' and '5 Angaben eingetragen, 3 fehlen' in fill['summary']
    attached = with_artifacts(draft, {'drafts': [{'form_id': 'pva_pflegegeld', 'draft_id': 'd1'}]})
    assert {s['id']: s for s in attached['steps']}['antrag:pva_pflegegeld']['artifacts'][0]['ref'] == 'd1'
    done = form_progress(draft, 'fertig', form_id='pva_pflegegeld', title=title)
    assert {s['id']: s['status'] for s in done['steps']}['formular-angaben'] == 'done'
    cancelled = form_progress(choosing, 'abgebrochen')
    assert {s['status'] for s in cancelled['steps']} == {'skipped'}


def test_status_question_is_answered_from_the_plan():
    current = form_progress(empty_plan(), 'waehlen')
    text = status_reply(current, 'Wo stehe ich?')
    assert 'Formular auswählen** – in Arbeit' in text and 'Als Nächstes: **Formular auswählen**' in text
    assert status_reply(empty_plan(), 'Wo stehe ich?') is None
    assert status_reply(current, 'Wie beantrage ich Pflegegeld?') is None


def _streaming(text='Antwort.'):
    chunks = [{'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


def test_chat_emergency_medical_complaint_and_status(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        if body.get('stream'):
            return _streaming('Bei Fragen hilft 1450 [Q1]. Wenn Sie möchten, suche ich Ihnen eine Ordination?')
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            question = json.loads(body['messages'][1]['content'])['nachricht']
            if 'Mutter' in question:
                return response(plan('rueckfrage', suchfrage=question, rueckfrage='In welchem Bundesland wohnt Ihre Mutter?',
                                     warum='Davon hängt das Angebot ab.', optionen=['Wien', 'Steiermark']))
            # A model refusal for a complaint must not reach the person.
            return response({**plan('direkt', suchfrage=question), 'antwort': 'Ich kann nicht medizinisch helfen.'})
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1',
                         'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'}]})

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)

        def turn(text):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            return next(e['data'] for e in events if e['event'] == 'result')

        crisis = turn('Ich will mich jetzt umbringen.')
        assert crisis['status'] == 'direkt' and '142' in crisis['antwort'] and '144' in crisis['antwort']
        assert calls == []  # no model call before help

        # A medical decision is searched without the planner; quotes only, no paraphrase, plus the way to the doctor.
        medical = turn('Soll ich Metformin absetzen?')
        assert medical['status'] == 'belegt' and medical['erklaerung'] is None
        assert 'Ärztenotdienst 141' in medical['wegweiser'] and 'entscheidet Ihre Ärztin' in medical['wegweiser']
        assert not any(c['response_format']['json_schema']['name'] == 'lotse_plan' for c in calls if 'response_format' in c)
        assert client.get('/api/v1/chat/plan').json()['steps'] == []

        pain = turn('ich habe kopfweh was soll ich machen?')
        assert pain['status'] == 'belegt' and 'Hausärztin' in pain['wegweiser'] and '141' in pain['wegweiser']
        assert pain['erklaerung']['text'] == 'Bei Fragen hilft 1450 [Q1].'

        turn('Meine Mutter braucht Hilfe im Alltag')
        status = turn('Wo stehe ich?')
        assert status['status'] == 'direkt' and 'In welchem Bundesland wohnt Ihre Mutter?** – in Arbeit' in status['antwort']
        assert client.get('/api/v1/chat/plan').json()['steps'][0]['status'] == 'in_progress'


def test_form_turns_are_recorded_in_usage_telemetry(tmp_path):
    from backend.telemetry import Telemetry
    from backend.usage import UsageMeter
    telemetry = Telemetry(tmp_path / 'queries.sqlite', ['search_knowledge'])
    telemetry.record_usage('gpt-test', UsageMeter().summary(), 'formular')


def test_medical_decision_without_sources_gets_the_route(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)

    def handle(request):
        body = json.loads(request.content)
        if body['response_format']['json_schema']['name'] == 'lotse_plan':
            raise AssertionError('medical questions skip the planner')
        return response({'weiss_ich_nicht': True, 'aussagen': []})

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Soll ich meine Insulindosis verdoppeln?'}).text)
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'direkt' and 'Hausärztin' in result['antwort'] and '141' in result['antwort']
