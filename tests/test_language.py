"""The person's language: detection, fixed texts per language and a multilingual demo chat."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import safety
from backend.language import (LANGUAGES, detect, dont_know, immediate_reply, initial, localize_answer, text,
                              translate)
from backend.main import create_app
from backend.models import AnswerResponse
from backend.plan import add_clarification, answer_clarifications, empty_plan
from backend.planner import parse_plan
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start

NUMBERS = ('142', '144', '1450', '141', '01 406 43 43')
SAFETY_TEXTS = (safety.CRISIS_REPLY, safety.EMERGENCY_REPLY, safety.POISONING_REPLY, safety.MEDICAL_REPLY,
                safety.ROUTE, safety.MEDICAL_ROUTE, safety.MEDICAL_PART)
QUOTE = 'Zuständiger Sozialversicherungsträger: ÖGK.'


@pytest.mark.parametrize('message,code', [
    ('My mother can no longer manage alone at home. What can I do?', 'en'),
    ('How long does the health insurance pay sick pay?', 'en'),
    ('What is Pflegegeld and how do I get it for my dad?', 'en'),
    ('Annem artık evde yalnız yaşayamıyor, ne yapmalıyım?', 'tr'),
    ('Annem için Pflegegeld nasıl başvurulur?', 'tr'),
    ('Moja majka ne može više sama živjeti. Šta trebam uraditi?', 'bs'),
    ('Koji dokumenti su potrebni za Pflegegeld?', 'bs'),
    ('Як оформити Pflegegeld для моєї мами?', 'uk'),
    ('Које документе треба да предам за Pflegegeld? Моја мајка је болесна.', 'sr'),
    ('أمي لم تعد تستطيع العيش وحدها، ماذا أفعل؟', 'ar'),
    ('Wie beantrage ich Pflegegeld für meine Mutter?', 'de'),
    ('mei Mama braucht jetzt Hüfe, wos muas i tun', 'de'),
    ('I bin seit 3 Wochn im Krankenstand, kriag i weiterhin a Göd?', 'de'),
    ('Steiermark', None), ('Graz', None), ('Pflegegeld', None), ('42', None)])
def test_detects_the_language_of_a_message(message, code):
    assert detect(message) == code


def test_choice_beats_detection_and_neutral_replies_keep_the_last_language():
    assert initial('tr', 'Meine Mutter braucht Hilfe.', None) == ('tr', True)
    assert initial(None, 'How do I apply?', 'de') == ('en', True)
    assert initial(None, 'Graz', 'en') == ('en', True)
    assert initial(None, 'Pflegegeld', 'en') == ('en', True)
    assert initial(None, 'Graz', None) == ('de', False)
    # A longer message that is not clearly one language is left to the planner.
    assert initial(None, 'Pflegegeld Stufe 3 Graz 2026', 'en') == ('en', False)


@pytest.mark.parametrize('german', SAFETY_TEXTS)
@pytest.mark.parametrize('code', [c for c in LANGUAGES if c != 'de'])
def test_every_safety_text_is_translated_with_the_same_numbers(german, code):
    translated = translate(german, code)
    assert translated != german
    for number in NUMBERS:
        assert (number in german) == (number in translated), (code, number)
    assert translated.count('**') == german.count('**')


def test_unknown_texts_stay_german():
    assert translate('Freier Modelltext.', 'en') == 'Freier Modelltext.'
    assert translate(safety.ROUTE, 'de') == safety.ROUTE


@pytest.mark.parametrize('message,expected', [
    ('I want to kill myself', safety.CRISIS_REPLY), ('Ne želim više da živim', safety.CRISIS_REPLY),
    ('I have chest pain and can\'t breathe', safety.EMERGENCY_REPLY),
    ('Göğsümde ağrı var, nefes alamıyorum', safety.EMERGENCY_REPLY),
    ('Моя дитина ковтнула таблетки, можливо отруєння', safety.POISONING_REPLY),
    ('طفلي ابتلع منظف', safety.POISONING_REPLY),
    ('Ich will mich jetzt umbringen.', safety.CRISIS_REPLY),
    ('How do I apply for Pflegegeld?', None), ('Kako se podnosi zahtjev za Pflegegeld?', None)])
def test_emergencies_are_recognised_in_other_languages(message, expected):
    assert immediate_reply(message) == expected


def test_fixed_answer_parts_are_localised_but_quotes_stay_german_originals():
    answer = AnswerResponse(status='belegt', antwort=f'In den Unterlagen steht:\n\n„{QUOTE}“ [Q1]', quellen=[],
                            aussagen=[], wegweiser=safety.ROUTE)
    localize_answer(answer, 'en')
    assert answer.antwort == f'Original quotes from the documents (in German):\n\n„{QUOTE}“ [Q1]'
    assert '1450' in answer.wegweiser and 'family doctor' in answer.wegweiser
    unknown = AnswerResponse(status='nicht_belegt', antwort='Das weiß ich nicht. Dazu finde ich nichts.',
                             quellen=[], aussagen=[])
    assert localize_answer(unknown, 'tr').antwort == text('unknown', 'tr')
    german = AnswerResponse(status='direkt', antwort=safety.EMERGENCY_REPLY, quellen=[], aussagen=[])
    assert localize_answer(german, 'de').antwort == safety.EMERGENCY_REPLY


def _plan(**fields):
    return json.dumps({**plan('rueckfrage', suchfrage='Welche Hilfe gibt es zu Hause?',
                              rueckfrage='Which help is most urgent?', warum='This decides the next step.',
                              optionen=['Help at home', 'Pflegegeld', "I don't know"]), **fields})


def test_planner_options_and_language():
    chosen = parse_plan(_plan(sprache='de'), 'My mother needs help.', True, language='en')
    # An enumeration gets the "other" route in the conversation's language (backend/planner.py _with_other).
    assert chosen.language == 'en' and chosen.options == ['Help at home', 'Pflegegeld', 'Something else', "I don't know"]
    planned = parse_plan(_plan(sprache='uk'), 'Graz', True, fallback='en')
    assert planned.language == 'uk' and planned.options[-1] == dont_know('uk')
    fallback = parse_plan(_plan(), 'Graz', True, fallback='en')
    assert fallback.language == 'en'
    mixed = parse_plan(json.dumps({**plan('suche', suchfrage='Wie beantrage ich Pflegegeld?', folgefragen=[
        'Wie beantrage ich Pflegegeld?', 'Which documents do I need?', 'Welche Stelle ist zuständig?']), 'sprache': 'en'}),
        'Pflegegeld', True, language='en')
    assert mixed.follow_ups == ['Which documents do I need?']
    # The administrative limits hold in the person's language too.
    for question in ('What is your diagnosis?', 'Hangi ilaçları kullanıyor?', 'Яка ваша дата народження?'):
        assert parse_plan(_plan(rueckfrage=question), 'x', True, language='en').clarification is None
    arabic = parse_plan(json.dumps({**plan('suche', suchfrage='Wie beantrage ich Pflegegeld?',
                                           folgefragen=['ما هي الوثائق المطلوبة؟']), 'sprache': 'ar'}), 'x', True)
    assert arabic.follow_ups == ['ما هي الوثائق المطلوبة؟']


def test_dont_know_in_another_language_skips_the_open_step():
    current = add_clarification(empty_plan(), 'In which state does your mother live?')
    skipped = answer_clarifications(current, "I don't know", ['Vienna', 'Styria'], language='en')
    assert skipped['steps'][0]['status'] == 'skipped' and skipped['steps'][0]['summary'] == text('step_unknown', 'en')
    done = answer_clarifications(current, 'Styria', ['Vienna', 'Styria'], language='en')
    assert done['steps'][0]['summary'] == 'Your answer: “Styria”'


def _streaming(text):
    chunks = [{'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


def test_english_chat_is_answered_in_english_with_german_quotes(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        if body.get('stream'):
            return _streaming('The ÖGK is responsible for this [Q1]. Do you want more?')
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            data = json.loads(body['messages'][1]['content'])
            if data['nachricht'].startswith('My mother'):
                return response({**plan('rueckfrage', suchfrage='Welche Hilfe braucht meine Mutter?',
                                        rueckfrage='In which state does your mother live?',
                                        warum='This decides which local services apply.',
                                        optionen=['Vienna', 'Styria']), 'sprache': 'en'})
            return response({**plan('suche', suchfrage='Wer ist in der Steiermark zuständig?',
                                    folgefragen=['Which documents do I need?']), 'sprache': 'en'})
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': QUOTE}]})

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)

        def turn(body):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json=body).text)
            return next(e['data'] for e in events if e['event'] == 'result'), events

        first, _ = turn({'frage': 'My mother can no longer manage alone at home. What can I do?'})
        planner = json.loads(calls[0]['messages'][1]['content'])
        assert planner['sprache_vorgabe'] == 'en' and planner['sprache_bisher'] is None
        assert 'suchfrage bleibt immer Deutsch' in calls[0]['messages'][0]['content']
        assert first['status'] == 'rueckfrage' and first['sprache'] == 'en'
        assert first['rueckfrage']['optionen'] == ['Vienna', 'Styria', 'Something else', "I don't know"]

        calls.clear()
        second, events = turn({'frage': 'Styria'})
        planner = json.loads(calls[0]['messages'][1]['content'])
        # A place name is neutral: the conversation keeps its language.
        assert planner['sprache_vorgabe'] == 'en' and planner['sprache_bisher'] == 'en'
        assert second['status'] == 'belegt' and second['sprache'] == 'en'
        assert second['antwort'] == f'Original quotes from the documents (in German):\n\n„{QUOTE}“ [Q1]'
        assert second['aussagen'][0]['beleg'] == QUOTE
        assert second['erklaerung'] == {**second['erklaerung'], 'text': 'The ÖGK is responsible for this [Q1].',
                                        'sprache': 'en'}
        assert second['vorschlaege'] == ['Which documents do I need?']
        sources = next(e['data'] for e in events if e['event'] == 'sources')
        assert sources['antwort'].startswith('Original quotes')
        stream = next(c for c in calls if c.get('stream'))
        payload = json.loads(stream['messages'][1]['content'])
        assert payload['antwortsprache'] == 'Englisch' and payload['nachricht'] == 'Styria'
        assert payload['frage'] == 'Wer ist in der Steiermark zuständig?'
        assert stream['messages'][0]['content'].rstrip().endswith('und kurz erklären.')
        assert 'Antworte ausschließlich auf Englisch' in stream['messages'][0]['content']
        # The open clarification step is answered, in the person's language.
        steps = client.get('/api/v1/chat/plan').json()['steps']
        assert steps[0]['status'] == 'done' and steps[0]['summary'] == 'Your answer: “Styria”'


def test_choice_wins_and_a_german_explanation_is_labelled_german(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        if body.get('stream'):
            return _streaming('Sie stellen den Antrag bei der ÖGK [Q1], und das geht auch für Ihre Mutter.')
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            return response({**plan('suche', suchfrage='Wer ist für das Pflegegeld zuständig?'), 'sprache': 'de'})
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': QUOTE}]})

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
            json={'frage': 'Wer ist für das Pflegegeld meiner Mutter zuständig?', 'sprache': 'tr',
                  'leichte_sprache': True}).text)
        result = next(e['data'] for e in events if e['event'] == 'result')
        planner = json.loads(calls[0]['messages'][1]['content'])
        assert planner['sprache_vorgabe'] == 'tr' and planner['leichte_sprache_vorgabe'] is True
        assert result['sprache'] == 'tr' and result['antwort'].startswith('Belgelerden orijinal alıntılar')
        stream = next(c for c in calls if c.get('stream'))
        assert 'Antworte ausschließlich auf Türkisch' in stream['messages'][0]['content']
        assert 'Leichter Sprache' in stream['messages'][0]['content'] and '12 Wörter' in stream['messages'][0]['content']
        # The model answered in German anyway: never label that as Turkish.
        assert result['erklaerung']['sprache'] == 'de'


def test_emergency_in_english_gets_english_numbers_without_a_model_call(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)

    def handle(request):
        raise AssertionError('no model call before emergency help')

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        for body, expected in (({'frage': 'I have chest pain right now'}, translate(safety.EMERGENCY_REPLY, 'en')),
                               ({'frage': 'Ich habe starke Brustschmerzen jetzt.', 'sprache': 'ar'},
                                translate(safety.EMERGENCY_REPLY, 'ar'))):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json=body).text)
            result = next(e['data'] for e in events if e['event'] == 'result')
            assert result['status'] == 'direkt' and result['antwort'] == expected and '144' in result['antwort']
