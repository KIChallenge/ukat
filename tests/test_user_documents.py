"""The user's own documents: upload/list per account and context for chat turns."""
import json

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.runtime import LibraryRuntime
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import ORIGIN, enable, parse_events, start
from tests.test_memory import USER, VERIFIED, plan, stream_ok

DOC = 'doc_0123456789abcdef'
CONTEXT = {'dokumente': [{'id': DOC, 'datei': 'brief.pdf', 'art': 'Entlassungsbrief', 'status': 'ready',
                          'angehaengt': True, 'hinweise': [{'typ': 'recommendation', 'seite': 1,
                                                            'hinweis': 'Rehabilitation wird empfohlen.'}]}],
           'uebersicht': [{'id': DOC, 'datei': 'brief.pdf', 'art': 'Entlassungsbrief'}]}


class FakeKnowledge:
    def __init__(self):
        self.calls = []

    def upload_user_document(self, owner, filename, mime, data):
        self.calls.append(('upload', owner, filename, mime, data))
        if mime == 'text/plain':
            return {'error': {'code': 'unsupported_document', 'message': 'Only PDF, JPEG and PNG are supported.'}}
        return {'document_id': DOC, 'filename': filename, 'extraction_status': 'ready', 'facts': 1}

    def user_documents(self, owner):
        return {'documents': [{'document_id': DOC, 'filename': 'brief.pdf'}] if owner == 'u:jürgen@example.at' else []}

    def user_document_context(self, owner, attached, query):
        self.calls.append(('context', owner, attached, query))
        return CONTEXT

    def link_session_user(self, session, owner):
        self.calls.append(('link', session, owner))


def app_with(fake, handle=None):
    app = create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle) if handle else None)
    app.state.demo.documents.executor = LibraryRuntime(fake)
    return app


def test_upload_and_list_are_scoped_to_the_account(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    fake = FakeKnowledge()
    with TestClient(app_with(fake), base_url='https://testserver') as client:
        assert client.get('/api/v1/documents/mine').status_code == 400
        assert client.get('/api/v1/documents/mine', headers=USER).json()['documents'][0]['document_id'] == DOC
        assert client.get('/api/v1/documents/mine', headers={'X-SV-Nutzer': 'u:other'}).json() == {'documents': []}
        files = {'file': ('brief.pdf', b'%PDF-1.4', 'application/pdf')}
        assert client.post('/api/v1/documents/mine', headers=USER, files=files).status_code == 403
        ok = client.post('/api/v1/documents/mine', headers={**USER, **ORIGIN}, files=files)
        assert ok.status_code == 200 and ok.json()['document_id'] == DOC
        assert fake.calls[-1] == ('upload', 'u:jürgen@example.at', 'brief.pdf', 'application/pdf', b'%PDF-1.4')
        bad = client.post('/api/v1/documents/mine', headers={**USER, **ORIGIN},
                          files={'file': ('a.txt', b'x', 'text/plain')})
        assert bad.status_code == 415


def test_attached_documents_reach_planner_and_explanation(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    planner_inputs, planner_systems, explanation_inputs = [], [], []

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            explanation_inputs.append(json.loads(body['messages'][1]['content']))
            return stream_ok()
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            planner_systems.append(body['messages'][0]['content'])
            planner_inputs.append(json.loads(body['messages'][1]['content']))
            return response(plan(suchfrage='Wie beantrage ich eine Rehabilitation?'))
        return response(VERIFIED)

    fake = FakeKnowledge()
    with TestClient(app_with(fake, handle), base_url='https://testserver') as client:
        headers = {**start(client), **USER}
        assert client.post('/api/v1/chat/stream', headers=headers,
                           json={'frage': 'Was muss ich tun?', 'dokumente': ['../etc']}).status_code == 400
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Was muss ich tun?', 'dokumente': [DOC]}).text)
        assert any(e['event'] == 'status' and e['data']['phase'] == 'dokumente' for e in events)
        assert next(e['data'] for e in events if e['event'] == 'result')['status'] == 'belegt'
        assert planner_inputs[0]['dokumente'] == CONTEXT['dokumente']
        assert 'Dokumente:' in planner_systems[0]
        assert explanation_inputs[0]['aus_dokumenten'] == ['Entlassungsbrief (brief.pdf): Rehabilitation wird empfohlen.']
        kinds = [c[0] for c in fake.calls]
        assert kinds == ['link', 'context'] and fake.calls[1][1:3] == ('u:jürgen@example.at', [DOC])


def test_chat_without_account_has_no_document_context(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    planner_inputs = []

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            return stream_ok()
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            planner_inputs.append(json.loads(body['messages'][1]['content']))
            return response(plan(suchfrage='Pflegegeld'))
        return response(VERIFIED)

    fake = FakeKnowledge()
    with TestClient(app_with(fake, handle), base_url='https://testserver') as client:
        headers = start(client)
        client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Was ist Pflegegeld?', 'dokumente': [DOC]})
        assert 'dokumente' not in planner_inputs[0] and fake.calls == []
