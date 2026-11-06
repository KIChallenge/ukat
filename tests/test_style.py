"""Who the case is about, detail depth and plain language: detected, kept and passed to the prompts."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.style import (MEMORY_SHORT, addressee, clean_person, explanation_depth, lasting_memory, message_style,
                           session_style)
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start

BELEG = 'Zuständiger Sozialversicherungsträger: ÖGK.'


@pytest.mark.parametrize('message,expected', [
    ('Antworte bitte immer ganz kurz. Was ist die E-Card?', ('kurz', None, True)),
    ('Was ist Pflegegeld? Kurz bitte, ein Satz.', ('kurz', None, False)),
    ('jetzt bitte nur ganz kurz: wo?', ('kurz', None, False)),
    ('Bitte ganz ausführlich erklären: Reha nach Spital, wer zahlt?', ('ausfuehrlich', None, False)),
    ('Bitte antworte mir immer in einfacher Sprache. Was ist eine Kur?', (None, True, True)),
    ('Bitte in einfacher Sprache: Was ist eine Vorsorgeuntersuchung?', (None, True, False)),
    ('Bitte nicht mehr so kurz.', ('normal', None, True)),
    ('Wieder normale Sprache bitte.', (None, False, True)),
    # No style wish: "kurz" in another sense, Kurzzeitpflege, Kur.
    ('Ich war kurz im Spital, was nun?', (None, None, False)),
    ('Wie beantrage ich Kurzzeitpflege?', (None, None, False)),
    ('Wie beantrage ich eine Kur?', (None, None, False)),
    ('Meine Mutter kommt allein nicht mehr zurecht.', (None, None, False)),
])
def test_message_style(message, expected):
    assert message_style(message) == expected


def test_lasting_wish_holds_for_later_turns_one_off_does_not():
    always = [{'frage': 'Antworte bitte immer ganz kurz. Was ist die E-Card?'}]
    assert session_style(always, 'Was mache ich bei Verlust?') == ('kurz', False)
    # A one-off wish in this message wins, but does not change the lasting wish.
    assert session_style(always, 'Bitte jetzt ausführlich: wer zahlt?') == ('ausfuehrlich', False)
    once = [{'frage': 'Bitte ganz ausführlich: Reha, wer zahlt?'}]
    assert session_style(once, 'Und wo beantrage ich das?') == ('normal', False)
    simple = [{'frage': 'Bitte antworte mir immer in einfacher Sprache. Was ist eine Kur?'}]
    assert session_style(simple, 'Wie beantrage ich die?') == ('normal', True)
    mixed = [{'frage': 'Bitte ganz ausführlich. Und bitte immer in einfacher Sprache.'}]
    assert session_style(mixed, 'Wo beantrage ich das?') == ('normal', True)
    unrelated = [*always, {'frage': 'Meine Mutter kommt nicht mehr zurecht.'}]
    assert session_style(unrelated, 'Was nun?') == ('kurz', False)
    revoked = [*always, {'frage': 'Bitte nicht mehr so kurz.'}]
    assert session_style(revoked, 'Was kostet die E-Card?') == ('normal', False)


def test_account_memory_and_planner_guess_are_weaker_than_the_wording():
    assert session_style([], 'Was ist die E-Card?', [{'id': 1, 'text': MEMORY_SHORT}]) == ('kurz', False)
    assert session_style([], 'Was ist die E-Card? Bitte ausführlich.', [{'id': 1, 'text': MEMORY_SHORT}])[0] == \
        'ausfuehrlich'
    assert session_style([], 'Erklär mir Pflegegeld', planned_detail='ausfuehrlich', planned_simple=True) == \
        ('ausfuehrlich', True)
    assert session_style([], 'Erklär mir Pflegegeld', planned_detail='unsinn') == ('normal', False)
    assert lasting_memory('Bitte immer ganz kurz und in einfacher Sprache.') == [MEMORY_SHORT,
                                                                                'Antwortstil: leichte Sprache']
    assert lasting_memory('Bitte ganz kurz.') == []


def test_depth_scales_and_person_is_named():
    assert 'höchstens zwei kurze Sätze' in explanation_depth('kurz')
    assert 'ausführlich' in explanation_depth('ausfuehrlich')
    assert explanation_depth('normal') == explanation_depth('anything')
    assert clean_person('Vater') == 'Vater' and clean_person('ich selbst') == ''
    assert 'Ihr Vater' in addressee('Vater') and addressee('') == ''


def _streaming(text):
    chunks = [{'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


def test_chat_passes_person_and_lasting_style_to_answer_and_explanation(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    monkeypatch.setenv('AZURE_MAX_REQUESTS_PER_MINUTE', '60')
    calls = {'plan': [], 'answer': [], 'stream': []}

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            calls['stream'].append(body['messages'][0]['content'])
            return _streaming('Ihr Vater bekommt die Reha über die ÖGK [Q1].')
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            message = json.loads(body['messages'][1]['content'])['nachricht']
            calls['plan'].append(message)
            vater = 'Vater' in message or 'Vaters' in message
            return response({**plan('suche', suchfrage='Wie beantragt mein Vater Rehabilitation?'),
                             'antwort': '', 'merken': [], 'vergessen': [],
                             'betroffene_person': 'Vater' if vater else '',
                             'detailtiefe': 'normal', 'leichte_sprache': False})
        if name == 'lotse_schritte':
            return response({'schritte': []})
        system = body['messages'][0]['content']
        calls['answer'].append(system)
        claims = 6 if len(calls['answer']) == 3 else 4  # more than five claims are never published
        return response({'weiss_ich_nicht': False,
                         'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': BELEG}] * claims})

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)

        def turn(text):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            return next(e['data'] for e in events if e['event'] == 'result')

        detailed = turn('Im Entlassungsbrief meines Vaters steht ambulante Reha empfohlen. Was muss er tun? '
                        'Bitte ganz ausführlich. Und bitte immer in einfacher Sprache.')
        assert detailed['status'] == 'belegt' and len(detailed['aussagen']) == 4
        assert 'Ihr Vater' in calls['answer'][-1] and 'drei bis fünf Aussagen' in calls['answer'][-1]
        assert 'Ihr Vater' in calls['stream'][-1] and 'ausführlich' in calls['stream'][-1]
        assert 'Leichter Sprache' in calls['stream'][-1]
        assert detailed['erklaerung']['leichte_sprache'] is True

        # Next turn: no new wish. Depth falls back to normal (the first three claims), plain language stays.
        normal = turn('Und welche Unterlagen braucht man?')
        assert normal['status'] == 'belegt' and len(normal['aussagen']) == 3
        assert normal['erklaerung']['leichte_sprache'] is True
        assert 'höchstens drei Aussagen' in calls['answer'][-1] and 'Ihr Vater' not in calls['answer'][-1]

        too_many = turn('Antworte ab jetzt immer ganz kurz. Wer zahlt die Reha?')
        assert len(calls['answer']) == 3 and too_many['status'] == 'nicht_belegt'
        later = turn('Wo reiche ich das ein?')
        assert later['status'] == 'belegt' and len(later['aussagen']) == 2
        assert later['erklaerung']['leichte_sprache'] is True
        assert 'höchstens zwei Aussagen' in calls['answer'][-1]
        assert 'höchstens zwei kurze Sätze' in calls['stream'][-1] and 'Leichter Sprache' in calls['stream'][-1]
