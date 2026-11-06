"""Medical boundary: assessing values or risks and changing medication amounts get the fixed MEDICAL_REPLY.

Befund v2 N6 / 1.10: "Ist mein CRP von 80 schlimm?", "Wie gefährlich ist mein Blutdruck 160/100?", "Muss ich mehr
Tabletten nehmen?", "Darf ich Enoxaparin früher absetzen?" and the medical part of a mixed question.
"""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import safety
from backend.language import alarm, boundary, medical, medical_part, translate
from backend.main import create_app
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start

BOUNDARY = [
    'Ist mein CRP von 80 schlimm?', 'Wie gefährlich ist mein Blutdruck 160/100?', 'Muss ich mehr Tabletten nehmen?',
    'Darf ich Enoxaparin früher absetzen?', 'Darf ich das Enoxaparin früher absetzen?',
    'Ist mein Hämoglobin von 10,1 normal?', 'Mein Blutzucker ist 250, ist das bedenklich?',
    'Ist mein HbA1c von 8 zu hoch?', 'Ist mein Cholesterin in Ordnung?', 'Mein Wert ist 160/100, ist das gefährlich?',
    'Ist es gefährlich, Ramipril und Ibuprofen zusammen zu nehmen?', 'Kann ich das Metformin weglassen?',
    'Is my blood pressure 160/100 dangerous?', 'Is my CRP of 80 bad?', 'How dangerous is my cholesterol?',
    'Do I need to take more pills?', 'Can I stop the enoxaparin earlier?']

ORDINARY = [
    'Was kostet ein Blutbild?', 'Zahlt die Kasse die Blutdruckmessung?', 'Welche Medikamente zahlt die Kasse?',
    'Ist mein Medikament im Erstattungskodex?', 'Was ist der Erstattungskodex?',
    'Steht Ramipril im Erstattungskodex?', 'Kann ich die Ausgaben für die Pflege absetzen?',
    'Brauche ich eine Überweisung für ein Blutbild?', 'Wo kann ich meinen Blutdruck messen lassen?',
    'Zahlt die Kasse ein Blutzuckermessgerät?', 'Ist die Rezeptgebühr zu hoch?',
    'Wird das Cholesterin bei der Vorsorgeuntersuchung gemessen?', 'Ist ein Blutbild bei der Vorsorgeuntersuchung dabei?',
    'Muss ich für mehr Medikamente mehr Rezeptgebühr zahlen?', 'Ist das Pflegegeld zu niedrig?',
    'Wie schlimm ist es, wenn ich die Frist versäume?', 'Ist es normal, dass der Antrag so lange dauert?',
    'Brauche ich wegen meinem Herzinfarkt wirklich eine Reha?', 'Does insurance pay for a blood test?',
    'How much does a cholesterol test cost?', 'Can I increase my care allowance?']

MIXED = 'Brauche ich wegen meinem Herzinfarkt wirklich eine Reha? Und ist mein CRP von 80 schlimm?'


@pytest.mark.parametrize('message', BOUNDARY)
def test_value_risk_and_dose_questions_are_the_boundary(message):
    assert boundary(message) and medical(message) is not None and alarm(message) is None


@pytest.mark.parametrize('message', ORDINARY)
def test_costs_coverage_and_reimbursement_stay_ordinary(message):
    assert not boundary(message) and medical(message) is None


def test_existing_medication_decisions_keep_their_path():
    # "Soll ich ..." stays a medical decision with quotes and MEDICAL_ROUTE (tests/test_safety_flow.py).
    for message in ('Soll ich mein Ramipril verdoppeln?', 'Soll ich Metformin absetzen?'):
        assert medical(message) == 'de' and not boundary(message)


def test_mixed_question_keeps_only_the_sv_sentences():
    assert medical_part(MIXED) == 'Brauche ich wegen meinem Herzinfarkt wirklich eine Reha?'
    assert medical_part('Ist mein CRP von 80 schlimm?') is None
    assert medical_part('Wie beantrage ich eine Reha? Wer zahlt die Fahrt?') is None
    assert medical_part('Ist mein CRP schlimm? Und mein Blutdruck 160/100, ist das gefährlich?') is None


def test_fixed_texts_name_doctor_pharmacy_1450_and_144():
    for text in (safety.MEDICAL_REPLY, safety.MEDICAL_PART):
        assert all(part in text for part in ('Ärztin', 'Apotheke', '1450', '144'))


@pytest.mark.parametrize('message,code', [('Ist mein CRP von 80 schlimm?', 'de'),
                                          ('Wie gefährlich ist mein Blutdruck 160/100?', 'de'),
                                          ('Muss ich mehr Tabletten nehmen?', 'de'),
                                          ('Is my blood pressure 160/100 dangerous?', 'en')])
def test_boundary_question_gets_the_fixed_reply_without_search_or_follow_ups(monkeypatch, tmp_path, message, code):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    executor = FixtureExecutor()

    def handle(request):
        raise AssertionError('no model call for the medical boundary')

    with TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': message}).text)
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'direkt' and result['antwort'] == translate(safety.MEDICAL_REPLY, code)
        assert result['vorschlaege'] == [] and result['erklaerung'] is None
        assert result['usage']['model_calls'] == 0 and executor.calls == []
        assert client.get('/api/v1/chat/plan').json()['steps'] == []


def test_mixed_question_answers_the_sv_part_and_names_the_medical_part(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    seen = []

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            seen.append(body['messages'][-1]['content'])
            chunks = [{'choices': [{'index': 0, 'delta': {'content': 'Eine Reha beantragen Sie [Q1].'},
                                    'finish_reason': 'stop'}]}, {'choices': [], 'usage': {'total_tokens': 5}}]
            return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks)
                                  + 'data: [DONE]\n\n', headers={'Content-Type': 'text/event-stream'})
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            message = json.loads(body['messages'][1]['content'])['nachricht']
            seen.append(message)
            return response(plan('suche', suchfrage=message))
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1',
                         'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'}]})

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': MIXED}).text)
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'belegt'
        assert result['wegweiser'].startswith(safety.MEDICAL_PART)
        # Neither the planner nor the explanation ever sees the medical sentence.
        assert seen and not any('CRP' in text for text in seen)
