"""A demo turn finishes within SV_AGENT_TIMEOUT_SECONDS with the evidence it has, instead of a 504."""
import asyncio
import json
import time
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from backend.agent import PublicAgent
from backend.main import create_app
from backend.usage import UsageMeter
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start
from tests.test_langchain_agent import call, choice, service

OK_QUOTE = 'Zuständiger Sozialversicherungsträger: ÖGK.'


def setup(monkeypatch, tmp_path, seconds, agent=True):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    monkeypatch.setenv('SV_AGENT_TIMEOUT_SECONDS', str(seconds))
    monkeypatch.setenv('SV_AGENT_ENABLED', 'true' if agent else 'false')
    monkeypatch.setenv('AZURE_MAX_REQUESTS_PER_MINUTE', '60')


def stream(text='Die ÖGK ist zuständig.'):
    chunks = [{'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


def kind(body):
    if body.get('stream'):
        return 'erklaerung'
    if 'tools' in body:
        return 'agent'
    return body['response_format']['json_schema']['name']


def run_turn(client, frage='Welche Unterlagen brauche ich?'):
    headers = start(client)
    began = time.monotonic()
    events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': frage}).text)
    return events, time.monotonic()-began


def test_slow_evidence_agent_stops_gathering_and_answers_within_the_budget(monkeypatch, tmp_path):
    # Every agent round is slow and the agent never declares itself done: before, 20 rounds ran into a 504.
    setup(monkeypatch, tmp_path, 9)
    rounds = []
    async def handle(request):
        body = json.loads(request.content)
        if kind(body) == 'agent':
            rounds.append(body)
            await asyncio.sleep(1)
            return httpx.Response(200, json={'choices': [{'message': {'content': None, 'tool_calls': [
                {'id': f'call_{len(rounds)}', 'type': 'function', 'function': {'name': 'search_knowledge',
                 'arguments': json.dumps({'query': f'Unterlagen {len(rounds)}', 'limit': 3})}}]},
                'finish_reason': 'tool_calls'}]})
        if kind(body) == 'erklaerung':
            return stream()
        if kind(body) == 'lotse_plan':
            return response(plan(suchfrage='Welche Unterlagen brauche ich für Pflegegeld?'))
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': OK_QUOTE}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        events, took = run_turn(client)
        assert events[-1]['data'] == {'ok': True}, events[-2:]
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'belegt' and result['abbruch'] == 'time_limit'
        assert result['erklaerung']['text'] == 'Die ÖGK ist zuständig.'
        # Gathering ended with the agent's share of the budget, not after MAX_ROUNDS.
        assert 2 <= len(rounds) < PublicAgent.MAX_ROUNDS and took < 9
        assert len(client.get('/api/v1/chat/history').json()['turns']) == 1


def test_slow_quote_selection_is_answered_and_saved_instead_of_a_504(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, 3, agent=False)
    async def handle(request):
        body = json.loads(request.content)
        if kind(body) == 'lotse_plan':
            return response(plan(suchfrage='Welche Unterlagen brauche ich für Pflegegeld?'))
        await asyncio.sleep(10)
        return response({'weiss_ich_nicht': True, 'aussagen': []})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        events, took = run_turn(client)
        assert not any(e['event'] == 'error' for e in events) and events[-1]['data'] == {'ok': True}
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'nicht_belegt' and 'zu lange gedauert' in result['antwort']
        assert result['quellen'] == result['aussagen'] == []
        assert took < 3
        # The question stays in the history, so the next turn keeps its context.
        turns = client.get('/api/v1/chat/history').json()['turns']
        assert [t['frage'] for t in turns] == ['Welche Unterlagen brauche ich?']


def test_slow_explanation_keeps_the_verified_quotes(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, 3, agent=False)
    async def handle(request):
        body = json.loads(request.content)
        if kind(body) == 'erklaerung':
            await asyncio.sleep(10)
            return stream()
        if kind(body) == 'lotse_plan':
            return response(plan(suchfrage='Wer ist zuständig?'))
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': OK_QUOTE}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        events, took = run_turn(client)
        assert events[-1]['data'] == {'ok': True}
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'belegt' and result['erklaerung'] is None
        assert result['aussagen'][0]['beleg'] == OK_QUOTE
        assert took < 3
        assert len(client.get('/api/v1/chat/history').json()['turns']) == 1


def test_slow_navigation_planner_falls_back_to_the_question_as_asked(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, 4, agent=False)
    kinds = []
    async def handle(request):
        body = json.loads(request.content); kinds.append(kind(body))
        if kind(body) == 'lotse_plan':
            await asyncio.sleep(10)
        if kind(body) == 'erklaerung':
            return stream()
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': OK_QUOTE}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        events, took = run_turn(client, 'Rehabilitation')
        assert events[-1]['data'] == {'ok': True}
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'belegt' and result['vorschlaege'] == []
        assert kinds[:3] == ['lotse_plan', 'belegte_antwort', 'erklaerung'] and took < 4


def test_plan_revision_only_runs_with_time_left(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, 6, agent=False)
    kinds = []
    async def handle(request):
        body = json.loads(request.content); kinds.append(kind(body))
        if kind(body) == 'erklaerung':
            # Leaves less than REVISION_SECONDS after the explanation.
            await asyncio.sleep(1.5)
            return stream()
        if kind(body) == 'lotse_plan':
            return response(plan(suchfrage='Wie beantrage ich Pflegegeld?'))
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': OK_QUOTE}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        events, _ = run_turn(client, 'Wie beantrage ich Pflegegeld?')
        assert events[-1]['data'] == {'ok': True}
        assert not any(e['event'] == 'status' and e['data']['phase'] == 'plan' for e in events)
        assert kinds == ['lotse_plan', 'belegte_antwort', 'erklaerung']


class SlowPlanner:
    settings = SimpleNamespace(openai_model='synthetic-model')

    def __init__(self, delay):
        self.delay, self.requests = delay, 0

    async def complete(self, body, meter):
        self.requests += 1
        await asyncio.sleep(self.delay)
        return choice(call('search_knowledge', {'query': 'Rehabilitation', 'limit': 1}, self.requests))


def test_agent_keeps_found_evidence_when_a_planning_round_hits_the_deadline(tmp_path):
    planner = SlowPlanner(0.6)
    async def run():
        loop = asyncio.get_running_loop()
        return await PublicAgent(planner, service(tmp_path)).gather(
            'Rehabilitation', UsageMeter(), deadline=loop.time()+PublicAgent.MIN_ROUND_SECONDS+1)
    began = time.monotonic()
    result = asyncio.run(run())
    # Round 1 finishes; round 2 starts with less than MIN_ROUND_SECONDS+0.4 left and is cut at the deadline.
    assert result.reason == 'time_limit' and result.mode == 'agent' and result.hits
    assert time.monotonic()-began < PublicAgent.MIN_ROUND_SECONDS+1.5


def test_agent_without_time_for_a_round_falls_back_to_one_search(tmp_path):
    planner = SlowPlanner(0)
    async def run():
        return await PublicAgent(planner, service(tmp_path)).gather(
            'Rehabilitation', UsageMeter(), deadline=asyncio.get_running_loop().time()+1)
    result = asyncio.run(run())
    assert planner.requests == 0
    assert result.reason == 'time_limit' and result.mode == 'rueckfall' and result.hits


def test_second_quote_selection_is_skipped_without_time_left(monkeypatch):
    configure(monkeypatch)
    calls = []
    def handle(request):
        calls.append(request)
        return response({'weiss_ich_nicht': False, 'aussagen': [
            {'text': 'x', 'quellen_id': 'Q1', 'beleg': 'Dieser Satz steht in keiner Quelle.'}]})
    from backend.assistant import AzureAssistant
    from backend.models import EvidenceHit
    hit = EvidenceHit(title='T', excerpt=OK_QUOTE, citation='C', read={})
    async def run():
        assistant = AzureAssistant(transport=httpx.MockTransport(handle))
        return await assistant.answer('Rehabilitation', [hit],
            deadline=asyncio.get_running_loop().time()+AzureAssistant.RETRY_SECONDS-1)
    result = asyncio.run(run())
    assert result.status == 'nicht_belegt' and len(calls) == 1
