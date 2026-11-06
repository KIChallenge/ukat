"""§ 5 BPGG amounts are statutory base amounts, never presented as today's Pflegegeld."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.amounts import BASE_AMOUNT_NOTE, base_amount_note, with_base_amount_note
from backend.main import create_app
from backend.models import AnswerClaim, AnswerSource
from tests.fixtures import FixtureExecutor, search_result
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start

STUFE_1 = 'in Stufe 1 ............................................... 157,30 Euro'
LAW_READ = {'tool': 'read_law_section', 'args': {'law_id': 'BPGG', 'unit': 'PARA', 'number': '5', 'offset': 0, 'limit': 2000}}


def source(citation='§ 5 BPGG', read=LAW_READ, excerpt='Das Pflegegeld beträgt monatlich ' + STUFE_1):
    return AnswerSource(id='Q1', title='Bundespflegegeldgesetz', excerpt=excerpt, citation=citation, read=read)


def claim(beleg=STUFE_1):
    return AnswerClaim(text=beleg, quellen_id='Q1', beleg=beleg)


@pytest.mark.parametrize('citation,read', [
    ('§ 5 BPGG', LAW_READ),
    ('§ 5 BPGG', {'tool': 'search_knowledge', 'args': {}}),
    ('Bundespflegegeldgesetz', LAW_READ),
    ('§ 5 Abs. 1 BPGG', {'tool': 'read_law_section', 'args': {'law_id': 'bpgg', 'number': 5}})])
def test_amount_from_base_amount_section_gets_the_note(citation, read):
    assert base_amount_note([source(citation, read)], [claim()]) == BASE_AMOUNT_NOTE


@pytest.mark.parametrize('citation,read,beleg', [
    ('§ 5a BPGG', {'tool': 'read_law_section', 'args': {'law_id': 'BPGG', 'number': '5a'}}, STUFE_1),
    ('§ 4 BPGG', {'tool': 'read_law_section', 'args': {'law_id': 'BPGG', 'number': '4'}}, STUFE_1),
    ('§ 5 ASVG', {'tool': 'read_law_section', 'args': {'law_id': 'ASVG', 'number': '5'}}, STUFE_1),
    ('§ 5 BPGG', LAW_READ, 'Das Pflegegeld gebührt zwölfmal jährlich.')])
def test_other_sections_or_quotes_without_amount_get_no_note(citation, read, beleg):
    assert base_amount_note([source(citation, read, excerpt=beleg)], [claim(beleg)]) is None


def test_note_is_appended_once_and_never_to_empty_text():
    text = with_base_amount_note('Für Stufe 1 sind 157,30 Euro vorgesehen [Q1].', BASE_AMOUNT_NOTE)
    assert text.endswith(BASE_AMOUNT_NOTE) and with_base_amount_note(text, BASE_AMOUNT_NOTE) == text
    assert with_base_amount_note('', BASE_AMOUNT_NOTE) == ''
    assert with_base_amount_note('Text', None) == 'Text'
    said = ('In Stufe 1 beträgt der gesetzliche Grundbetrag 157,30 Euro [Q1]. Den aktuellen Betrag erfahren Sie '
            'bei der zuständigen Stelle.')
    assert with_base_amount_note(said, BASE_AMOUNT_NOTE) == said
    half = 'In Stufe 1 beträgt der gesetzliche Grundbetrag 157,30 Euro [Q1].'
    assert with_base_amount_note(half, BASE_AMOUNT_NOTE).endswith(BASE_AMOUNT_NOTE)
    assert 'Grundbeträge' in BASE_AMOUNT_NOTE and 'zuständigen Stelle' in BASE_AMOUNT_NOTE


class LawExecutor(FixtureExecutor):
    """Search returns § 5 BPGG as a law passage."""

    def __call__(self, name, arguments, *, account_id=None):
        if name != 'search_knowledge':
            return super().__call__(name, arguments, account_id=account_id)
        self.calls.append((name, arguments, account_id))
        result = search_result(arguments['query'], 'Das Pflegegeld beträgt monatlich ' + STUFE_1)
        for passage in result['results']:
            passage.update(source_type='law', title='Bundespflegegeldgesetz', citation='§ 5 BPGG', read=LAW_READ)
        return result


def model_claim():
    return response({'weiss_ich_nicht': False, 'aussagen': [{'text': STUFE_1, 'quellen_id': 'Q1', 'beleg': STUFE_1}]})


def test_api_answer_marks_the_base_amount(monkeypatch):
    configure(monkeypatch)
    with TestClient(create_app(LawExecutor(), azure_transport=httpx.MockTransport(lambda r: model_claim()))) as client:
        body = client.post('/api/v1/frage', json={'frage': 'Wie hoch ist Pflegegeld Stufe 1?'}).json()
    assert body['status'] == 'belegt' and '157,30 Euro' in body['antwort']
    assert body['antwort'].endswith(BASE_AMOUNT_NOTE)


def test_chat_explanation_never_presents_the_base_amount_as_current(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    explanation_prompts = []

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            explanation_prompts.append(body['messages'])
            # The model states the amount as if it were paid today.
            chunks = [{'choices': [{'index': 0, 'delta': {'content': 'Pflegegeld Stufe 1 beträgt 157,30 Euro [Q1].'},
                                    'finish_reason': 'stop'}]}, {'choices': [], 'usage': {'total_tokens': 5}}]
            return httpx.Response(200, headers={'Content-Type': 'text/event-stream'},
                text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n')
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            return response(plan('suche', suchfrage='Wie hoch ist Pflegegeld Stufe 1?'))
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return model_claim()

    with TestClient(create_app(LawExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Wie hoch ist Pflegegeld Stufe 1?'}).text)
    result = next(e['data'] for e in events if e['event'] == 'result')
    assert result['status'] == 'belegt'
    assert result['erklaerung']['text'] == 'Pflegegeld Stufe 1 beträgt 157,30 Euro [Q1].\n\n' + BASE_AMOUNT_NOTE
    streamed = ''.join(e['data']['text'] for e in events if e['event'] == 'explanation_delta')
    assert streamed == result['erklaerung']['text']
    system, user = explanation_prompts[0]
    assert 'gesetzlichen Grundbetrag' in system['content']
    assert json.loads(user['content'])['betragshinweis'] == BASE_AMOUNT_NOTE
