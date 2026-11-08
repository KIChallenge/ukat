"""Per-user memory: saved from chat, used in later chats, summarized, edited via tools, deleted."""
import json
from urllib.parse import quote

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.memory_store import MemoryStore
from backend.planner import parse_plan
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import ORIGIN, enable, parse_events, start

USER = {'X-SV-Nutzer': quote('u:jürgen@example.at')}


def plan(**kwargs):
    data = {'aktion': 'suche', 'suchfrage': '', 'rueckfrage': '', 'warum': '', 'optionen': [], 'folgefragen': [],
            'antwort': '', 'merken': [], 'vergessen': []}
    data.update(kwargs)
    return data


def text(content):
    return httpx.Response(200, json={'choices': [{'message': {'content': content}, 'finish_reason': 'stop'}]})


def stream_ok():
    chunks = [{'choices': [{'index': 0, 'delta': {'content': 'Antwort.'}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


VERIFIED = {'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1',
            'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'}]}


def test_store_dedupes_versions_and_isolates_users(tmp_path):
    store = MemoryStore(tmp_path / 'm.sqlite')
    a = store.add('u:a', 'Wohnt in Graz')
    assert store.add('u:a', '  wohnt   in graz ') is None
    assert store.add('u:b', 'Wohnt in Linz')['text'] == 'Wohnt in Linz'
    version = store.version('u:a')
    store.save_summary('u:a', 'Sie wohnen in Graz.', version)
    assert store.summary('u:a') == 'Sie wohnen in Graz.'
    store.update('u:a', a['id'], 'Wohnt in Wien')
    assert store.summary('u:a') is None  # stale after a change
    changes = store.apply('u:a', remember=['Hat zwei Kinder'], forget=[a['id']])
    assert changes == {'gemerkt': ['Hat zwei Kinder'], 'vergessen': ['Wohnt in Wien']}
    assert [m['text'] for m in store.list('u:a')] == ['Hat zwei Kinder']
    assert store.clear('u:a') == 1 and store.list('u:b')


def test_planner_memory_fields_only_forget_known_ids():
    p = parse_plan(json.dumps(plan(merken=['Wohnt in Graz', 'wohnt in graz'], vergessen=[3, 99, 'x'])),
                   'Ich wohne in Graz', True, [3])
    assert p.remember == ['Wohnt in Graz'] and p.forget == [3] and p.reply is None
    direct = parse_plan(json.dumps(plan(aktion='direkt', antwort='Gern, ich merke mir das.', folgefragen=['A?'])),
                        'Merk dir das', True)
    assert direct.reply == 'Gern, ich merke mir das.' and direct.follow_ups == []


def test_chat_saves_memory_and_next_chat_uses_it(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    planner_inputs, explanation_inputs = [], []

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            explanation_inputs.append(json.loads(body['messages'][1]['content']))
            return stream_ok()
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            planner_inputs.append(json.loads(body['messages'][1]['content']))
            if len(planner_inputs) == 1:
                return response(plan(aktion='direkt', antwort='Gern, das merke ich mir.', merken=['Wohnt in Graz']))
            return response(plan(suchfrage='Pflegegeld in der Steiermark'))
        return response(VERIFIED)

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = {**start(client), **USER}
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Merk dir, dass ich in Graz wohne'}).text)
        assert next(e['data'] for e in events if e['event'] == 'gedaechtnis') == {
            'gemerkt': ['Wohnt in Graz'], 'vergessen': []}
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'direkt' and result['antwort'] == 'Gern, das merke ich mir.'
        assert result['gedaechtnis']['gemerkt'] == ['Wohnt in Graz']
        assert result['usage']['model_calls'] == 1

        # A fresh chat session of the same user still sees the memory.
        client.request('DELETE', '/api/v1/demo/session', headers=headers)
        headers = {**start(client), **USER}
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Wie beantrage ich Pflegegeld?'}).text)
        assert next(e['data'] for e in events if e['event'] == 'result')['status'] == 'belegt'
        assert [m['text'] for m in planner_inputs[1]['gedaechtnis']] == ['Wohnt in Graz']
        assert explanation_inputs[-1]['ueber_person'] == ['Wohnt in Graz']

        # Another user sees nothing.
        other = {**headers, 'X-SV-Nutzer': 'u:someone-else'}
        assert client.get('/api/v1/memory', headers=other).json() == {'eintraege': [], 'zusammenfassung': None}


def test_overview_summary_edit_with_tools_and_delete(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    summaries, edit_rounds = [], []
    store_ids = {}

    def handle(request):
        body = json.loads(request.content)
        if body.get('tools'):
            edit_rounds.append(body)
            if len(edit_rounds) == 1:
                memory = json.loads(body['messages'][1]['content'])['gedaechtnis']
                store_ids['graz'] = memory[0]['id']
                calls = [{'id': 'c1', 'type': 'function', 'function': {'name': 'update_memory',
                          'arguments': json.dumps({'id': memory[0]['id'], 'text': 'Wohnt in Linz'})}},
                         {'id': 'c2', 'type': 'function', 'function': {'name': 'add_memory',
                          'arguments': json.dumps({'text': 'Mutter Anna braucht Pflege'})}}]
                return httpx.Response(200, json={'choices': [{'message': {'content': None, 'tool_calls': calls},
                                                              'finish_reason': 'tool_calls'}]})
            assert body['messages'][-1]['role'] == 'tool'
            return text('Ich habe Ihren Wohnort auf Linz geändert und Ihre Mutter ergänzt.')
        summaries.append(body)
        return text(f'Zusammenfassung {len(summaries)}.')

    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        app_memory = client.app.state.demo.memory.store
        app_memory.add('u:jürgen@example.at', 'Wohnt in Graz')
        overview = client.get('/api/v1/memory', headers=USER).json()
        assert overview['zusammenfassung'] == 'Zusammenfassung 1.'
        assert client.get('/api/v1/memory', headers=USER).json()['zusammenfassung'] == 'Zusammenfassung 1.'
        assert len(summaries) == 1  # cached until the memory changes

        assert client.post('/api/v1/memory/edit', headers=USER, json={'anweisung': 'Ich bin nach Linz gezogen'}
                           ).status_code == 403  # writes need the frontend origin
        edited = client.post('/api/v1/memory/edit', headers={**ORIGIN, **USER},
                             json={'anweisung': 'Ich bin nach Linz gezogen, meine Mutter Anna braucht Pflege'}).json()
        assert edited['antwort'].startswith('Ich habe Ihren Wohnort')
        assert [e['text'] for e in edited['eintraege']] == ['Wohnt in Linz', 'Mutter Anna braucht Pflege']
        assert edited['aenderungen'] == {'gemerkt': ['Mutter Anna braucht Pflege'], 'geaendert': ['Wohnt in Linz'],
                                         'vergessen': []}
        assert edited['zusammenfassung'] == 'Zusammenfassung 2.'

        assert client.request('DELETE', '/api/v1/memory', headers={**ORIGIN, **USER}).json() == {'geloescht': 2}
        assert client.get('/api/v1/memory', headers=USER).json() == {'eintraege': [], 'zusammenfassung': None}
        assert client.get('/api/v1/memory').status_code == 400  # no account header


def test_one_entry_is_deleted_with_its_cross_and_survives_a_restart(monkeypatch, tmp_path):
    """Regression (presentation 6 Nov): memory looked empty. Entries must persist across a server restart on the
    same database path, be listed, and be removable one by one without a model call."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    failing = httpx.MockTransport(lambda request: httpx.Response(429, json={'error': {'message': 'quota'}}))
    with TestClient(create_app(FixtureExecutor(), azure_transport=failing), base_url='https://testserver') as client:
        assert client.get('/health').json()['memory_ready'] is True
        store = client.app.state.demo.memory.store
        graz = store.add('u:jürgen@example.at', 'Wohnt in Graz')
        store.add('u:jürgen@example.at', 'Hat zwei Kinder')
    # New process, same path: nothing is lost.
    with TestClient(create_app(FixtureExecutor(), azure_transport=failing), base_url='https://testserver') as client:
        overview = client.get('/api/v1/memory', headers=USER).json()
        # The summary model fails (quota): the entries stay visible instead of an empty memory.
        assert [e['text'] for e in overview['eintraege']] == ['Wohnt in Graz', 'Hat zwei Kinder']
        assert overview['zusammenfassung'] is None
        assert client.delete(f"/api/v1/memory/{graz['id']}", headers=USER).status_code == 403  # needs origin
        gone = client.delete(f"/api/v1/memory/{graz['id']}", headers={**USER, **ORIGIN})
        assert gone.status_code == 200 and [e['text'] for e in gone.json()['eintraege']] == ['Hat zwei Kinder']
        assert client.delete(f"/api/v1/memory/{graz['id']}", headers={**USER, **ORIGIN}).status_code == 404
        other = {'X-SV-Nutzer': quote('u:someone-else')}
        assert client.delete('/api/v1/memory/1', headers={**other, **ORIGIN}).status_code == 404  # never another user's


def test_memory_never_keeps_identifiers_or_illnesses_from_chat(tmp_path):
    store = MemoryStore(tmp_path / 'm.sqlite')
    changes = store.apply('u:a', remember=['Wohnt in Graz', 'Versicherungsnummer 1234 010150', 'Hat Diabetes',
                                           'E-Mail anna@example.at', 'IBAN AT61 1904 3002 3457 3201',
                                           'Mutter bezieht Pflegegeld Stufe 3'])
    assert changes['gemerkt'] == ['Wohnt in Graz', 'Mutter bezieht Pflegegeld Stufe 3']
    assert store.add('u:a', 'Telefon 0664 1234567') is None
    assert store.add('u:a', 'Hat Diabetes', 'manuell')['text'] == 'Hat Diabetes'  # only when the person asks


def test_health_reports_an_unavailable_memory(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    blocker = tmp_path / 'file'
    blocker.write_text('x')
    monkeypatch.setenv('SV_DEMO_DB', str(blocker / 'demo.sqlite'))  # parent is a file: cannot be created
    with TestClient(create_app(FixtureExecutor()), base_url='https://testserver') as client:
        health = client.get('/health').json()
        assert health['memory_ready'] is False and health['memory_path_absolute'] is True
        r = client.get('/api/v1/memory', headers=USER)
        assert r.status_code == 503 and 'nicht erreichbar' in r.json()['detail']
