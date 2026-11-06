"""Prevention: one voluntary question about illnesses in the family, and nothing of the answer is kept."""
import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import vorsorge
from backend.main import create_app
from backend.planner import parse_plan
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, start
from tests.test_memory import USER, plan, stream_ok
from tests.test_plan import QUOTE, BenefitExecutor, proposal

FAMILY_DE = 'Gibt es in Ihrer Familie Erkrankungen wie Darmkrebs oder Diabetes?'


def ask(rueckfrage, suchfrage='Welche Vorsorgeuntersuchung passt zu mir?', warum='Davon hängt die Vorsorge ab.',
        optionen=('Darmkrebs', 'Diabetes')):
    return json.dumps(plan(aktion='rueckfrage', suchfrage=suchfrage, rueckfrage=rueckfrage, warum=warum,
                           optionen=list(optionen)))


@pytest.mark.parametrize('message', ['Welche Vorsorge ist für mich sinnvoll?', 'Ich möchte einen Gesundheitscheck machen',
                                     'Vorsorge'])
def test_prevention_asks_the_fixed_voluntary_family_question(message):
    p = parse_plan(ask(FAMILY_DE), message, True, language='de')
    assert p.clarification == vorsorge.QUESTION['de'] and 'freiwillig' in p.clarification
    assert p.why == vorsorge.WHY['de']
    assert p.options == ['Darmkrebs', 'Brustkrebs', 'Herz-Kreislauf-Erkrankungen', 'Diabetes', 'Andere Erkrankung',
                         'Keine bekannt', 'Möchte ich nicht sagen']


def test_family_question_is_in_the_persons_language():
    english = ask('Do your parents or siblings have illnesses such as bowel cancer?',
                  suchfrage='Welche Vorsorgeuntersuchungen gibt es?')
    p = parse_plan(english, 'Which check-ups make sense for me?', True, language='en')
    assert p.clarification == vorsorge.QUESTION['en'] and p.options[-2:] == ['None known', 'I would rather not say']
    arabic = parse_plan(ask('هل توجد في عائلتك أمراض مثل السرطان؟', suchfrage='Welche Vorsorge gibt es?'),
                        'ما الفحوصات الوقائية المناسبة لي؟', True, language='ar')
    assert arabic.clarification == vorsorge.QUESTION['ar'] and arabic.language == 'ar'
    assert all(len(vorsorge.OPTIONS[code]) == 7 for code in vorsorge.OPTIONS)
    # Asked once per chat: the fixed question is recognised in every language.
    assert all(vorsorge.is_family_question(q) for q in vorsorge.QUESTION.values())


@pytest.mark.parametrize('message,suchfrage,question', [
    ('Meine Mutter ist krank und kommt allein nicht zurecht', 'Welche Hilfe gibt es für die Mutter zu Hause?',
     'Gibt es in Ihrer Familie Erkrankungen wie Diabetes?'),
    ('Wie beantrage ich Pflegegeld für meinen Vater?', 'Wie beantrage ich Pflegegeld für den Vater?',
     'Hat Ihr Vater Krebs oder eine Herz-Kreislauf-Erkrankung?'),
    ('Ich brauche eine Reha', 'Wie beantrage ich eine Rehabilitation?', 'Welche Erkrankung hat Ihre Mutter?'),
    ('Ich brauche eine Reha', 'Wie beantrage ich eine Rehabilitation?', 'Welche Diagnose haben Sie?'),
])
def test_family_or_illness_questions_stay_blocked_outside_prevention(message, suchfrage, question):
    p = parse_plan(ask(question, suchfrage=suchfrage), message, True)
    assert p.clarification is None and p.question == suchfrage


@pytest.mark.parametrize('question', [
    'Haben Sie selbst Vorerkrankungen?', 'Haben Sie Beschwerden wie Schmerzen?',
    'Welche Symptome haben Sie?', 'Welche Medikamente nimmt Ihr Vater?', 'Welche Diagnose hat Ihre Mutter?',
    'Gibt es in Ihrer Familie Erkrankungen und haben Sie selbst Diabetes?',
])
def test_prevention_never_asks_about_own_health_medication_or_diagnoses(question):
    p = parse_plan(ask(question), 'Welche Vorsorge ist für mich sinnvoll?', True)
    assert p.clarification is None


def test_prevention_keeps_ordinary_administrative_clarifications():
    p = parse_plan(ask('Bei welcher Kasse sind Sie versichert?', optionen=('ÖGK', 'SVS')),
                   'Welche Vorsorge ist für mich sinnvoll?', True)
    assert p.clarification == 'Bei welcher Kasse sind Sie versichert?' and 'Anderer Träger' in p.options


def test_family_question_only_once_and_answer_never_remembered_or_suggested():
    p = parse_plan(ask(FAMILY_DE), 'Welche Vorsorge ist für mich sinnvoll?', True, family_asked=True)
    assert p.clarification is None
    answer = json.dumps(plan(suchfrage='Welche Früherkennung von Darmkrebs gibt es?',
        merken=['Vater hatte Darmkrebs', 'Familiäre Vorbelastung mit Diabetes', 'Wohnt in Linz'],
        folgefragen=['Was bedeutet Darmkrebs in der Familie für mich?', 'Wie hoch ist mein Risiko?',
                     'Wo kann ich die Vorsorgeuntersuchung machen?']))
    p = parse_plan(answer, 'Mein Vater hatte Darmkrebs', True, family_asked=True)
    assert p.remember == ['Wohnt in Linz']
    assert p.follow_ups == ['Wo kann ich die Vorsorgeuntersuchung machen?']
    # Without the family question nothing changes for memory (other branches decide what is kept there).
    assert parse_plan(answer, 'Ich wohne in Linz', True).remember[-1] == 'Wohnt in Linz'


def test_planner_prompt_allows_only_the_prevention_exception():
    assert 'genau einmal im Gespräch eine freiwillige Rückfrage' in vorsorge.PLANNER_RULES
    assert 'nie in merken' in vorsorge.PLANNER_RULES and 'eigenen Diagnosen' in vorsorge.PLANNER_RULES
    assert 'nie „Sie haben ein erhöhtes Risiko“' in vorsorge.EXPLANATION_RULE


def flow(monkeypatch, tmp_path, replies, revision=None):
    """A demo chat with a mocked model: planner replies in order, then quotes and explanation."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    seen = {'planner': [], 'plan': [], 'explanation': []}

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            seen['explanation'].append(body)
            return stream_ok()
        name = body.get('response_format', {}).get('json_schema', {}).get('name')
        if name == 'lotse_plan':
            seen['planner'].append(body)
            return httpx.Response(200, json={'choices': [{'message': {'content': replies[len(seen['planner']) - 1]},
                                                          'finish_reason': 'stop'}]})
        if name == 'lotse_schritte':
            seen['plan'].append(json.loads(body['messages'][1]['content']))
            return response(revision)
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': QUOTE}]})

    executor = BenefitExecutor()
    seen['search'] = executor.calls
    client = TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle)),
                        base_url='https://testserver')
    return client, seen


def test_vorsorge_flow_end_to_end_keeps_the_family_answer_out_of_memory_plan_and_statistics(
        monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    replies = [ask(FAMILY_DE),
               json.dumps(plan(suchfrage='Welche Früherkennung von Darmkrebs gibt es, auch bei familiärer Vorbelastung?',
                    merken=['Vater hatte Darmkrebs', 'Wohnt in Linz'], anliegen='ablauf',
                    folgefragen=['Was heißt Darmkrebs beim Vater für mich?', 'Wie vereinbare ich einen Termin?']))]
    revision = proposal(
        {'id': 'leistung:medizinische_rehabilitation', 'kind': 'leistung', 'titel': 'Vorsorgeuntersuchung',
         'status': 'in_progress', 'zusammenfassung': 'Wegen Darmkrebs beim Vater ist die Früherkennung sinnvoll.'},
        {'kind': 'klaeren', 'titel': 'Familiäre Vorbelastung besprechen', 'status': 'open'},
        {'kind': 'erledigen', 'titel': 'Termin vereinbaren', 'status': 'open',
         'zusammenfassung': 'Termin bei der Hausärztin oder beim Hausarzt.'})
    client, seen = flow(monkeypatch, tmp_path, replies, revision)
    with client:
        headers = {**start(client), **USER}
        first = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                         json={'frage': 'Welche Vorsorge ist für mich sinnvoll?'}).text)
        asked = next(e['data'] for e in first if e['event'] == 'rueckfrage')
        assert asked['frage'] == vorsorge.QUESTION['de'] and 'Möchte ich nicht sagen' in asked['optionen']
        # The question itself is no plan step, so its answer cannot become one.
        assert not any(e['event'] == 'plan' for e in first)

        second = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Darmkrebs'}).text)
        result = next(e['data'] for e in second if e['event'] == 'result')
        assert result['status'] == 'belegt' and result['vorschlaege'] == ['Wie vereinbare ich einen Termin?']
        assert result['gedaechtnis'] == {'gemerkt': ['Wohnt in Linz'], 'vergessen': []}
        # The planner knew the question was asked; the explanation got the prevention rule.
        assert vorsorge.PLANNER_RULES in seen['planner'][0]['messages'][0]['content']
        system = seen['explanation'][-1]['messages'][0]['content']
        assert 'Bei familiärer Vorbelastung empfehlen die Quellen' in system and 'Keine Risikoeinschätzung' in system
        # The plan model never sees the answer; changed steps never mention relatives or the family history.
        messages = seen['plan'][-1]['nachrichten_der_person']
        assert messages[-1] == vorsorge.REDACTED and 'Darmkrebs' not in json.dumps(messages, ensure_ascii=False)
        stored = json.dumps(client.get('/api/v1/chat/plan').json(), ensure_ascii=False)
        assert 'Termin vereinbaren' in stored
        for word in ('Vater', 'Darmkrebs', 'amiliär', 'Vorbelastung'):
            assert word not in stored

        memory = json.dumps(client.get('/api/v1/memory', headers=headers).json(), ensure_ascii=False)
        assert 'Wohnt in Linz' in memory and 'Darmkrebs' not in memory and 'Vater' not in memory
        statistics = json.dumps(client.get('/api/v1/statistik').json(), ensure_ascii=False)
        assert 'Darmkrebs' not in statistics and 'Familie' not in statistics
        # Only the chat history of this session keeps the answer, like any message.
        turns = client.get('/api/v1/chat/history').json()['turns']
        assert [t['frage'] for t in turns] == ['Welche Vorsorge ist für mich sinnvoll?', 'Darmkrebs']
    assert 'Darmkrebs' not in caplog.text


def test_declining_continues_with_general_prevention_and_never_asks_again(monkeypatch, tmp_path):
    # The model tries to ask the family question a second time; the server searches instead.
    replies = [ask(FAMILY_DE), ask(FAMILY_DE, suchfrage='Welche Leistungen bietet die Vorsorgeuntersuchung?')]
    client, seen = flow(monkeypatch, tmp_path, replies, proposal())
    with client:
        headers = {**start(client), **USER}
        client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Ich möchte zur Vorsorge'})
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Möchte ich nicht sagen'}).text)
        assert not any(e['event'] == 'rueckfrage' for e in events)
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'belegt' and result['gedaechtnis'] is None
        search = [c for c in seen['search'] if c[0] == 'search_knowledge']
        assert search[-1][1]['query'] == vorsorge.GENERAL_QUESTION
        plan_json = json.dumps(client.get('/api/v1/chat/plan').json(), ensure_ascii=False)
        assert 'nicht sagen' not in plan_json and 'Familie' not in plan_json


@pytest.mark.parametrize('reply', ['Möchte ich nicht sagen', 'Keine bekannt', 'Andere Erkrankung', 'Das weiß ich nicht',
                                   'I would rather not say', 'None known', 'Söylemek istemiyorum', 'Ne želim reći',
                                   'Не хочу говорити', 'لا أريد أن أقول'])
def test_declined_or_empty_answers_search_the_general_prevention_offers(reply):
    assert vorsorge.general_question(reply) == vorsorge.GENERAL_QUESTION


@pytest.mark.parametrize('reply', ['Darmkrebs', 'Mein Vater hatte Darmkrebs mit 50', 'Diabetes', 'Brustkrebs'])
def test_a_named_illness_group_is_searched_as_planned(reply):
    assert vorsorge.general_question(reply) is None


def test_open_klaeren_step_is_not_answered_with_the_family_answer(monkeypatch, tmp_path):
    replies = [ask('Möchten Sie Vorsorge, Bewegung oder Ernährung?', suchfrage='Was kann ich für meine Gesundheit tun?',
                   optionen=('Vorsorge', 'Bewegung')),
               ask(FAMILY_DE, suchfrage='Welche Vorsorgeangebote gibt es?'),
               json.dumps(plan(suchfrage='Welche Früherkennung von Brustkrebs gibt es?'))]
    client, seen = flow(monkeypatch, tmp_path, replies, proposal())
    with client:
        headers = start(client)
        for message in ('Ich möchte etwas für meine Gesundheit tun', 'Vorsorge', 'Brustkrebs'):
            client.post('/api/v1/chat/stream', headers=headers, json={'frage': message})
        steps = client.get('/api/v1/chat/plan').json()['steps']
        assert [s['summary'] for s in steps if s['id'].startswith('rueckfrage-')] == ['Ihre Antwort: „Vorsorge“']
        assert 'Brustkrebs' not in json.dumps(steps, ensure_ascii=False)
