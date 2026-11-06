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


# --- Plain-language explanation of an own document (backend.document_explanation) ---------------------------------

BEFUND = 'doc_00000000000000b1'
BEFUND_CONTEXT = {'dokumente': [], 'uebersicht': [{'id': BEFUND, 'datei': 'befund.pdf', 'art': 'Bildgebungsbefund',
                                                   'datum': '2023-08-06'}, {'id': DOC, 'datei': 'brief.pdf',
                                                                            'art': 'Entlassungsbrief'}]}
BEFUND_TEXT = {'id': BEFUND, 'datei': 'befund.pdf', 'art': 'Bildgebungsbefund', 'datum': '2023-08-06', 'status': 'ready',
               'seiten': ['Sonographie Abdomen\nPatient: [entfernt]\nBeurteilung: Leber unauffällig, kein Hinweis auf '
                          'Gallensteine.']}


class BefundKnowledge(FakeKnowledge):
    def __init__(self, text=BEFUND_TEXT):
        super().__init__()
        self.text = text

    def user_document_context(self, owner, attached, query):
        self.calls.append(('context', owner, attached, query))
        return BEFUND_CONTEXT

    def user_document_text(self, owner, document_id):
        self.calls.append(('text', owner, document_id))
        return {**self.text, 'id': document_id} if owner == 'u:jürgen@example.at' else {'error': {'code': 'not_found'}}


def explanation_stream(text='Das ist ein Ultraschallbefund vom 6. August 2023. Die Leber ist laut Befund unauffällig.'):
    chunks = [{'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': 'stop'}]},
              {'choices': [], 'usage': {'total_tokens': 5}}]
    return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                          headers={'Content-Type': 'text/event-stream'})


def befund_handler(calls, planned=None):
    def handle(request):
        body = json.loads(request.content)
        system = body['messages'][0]['content']
        if body.get('stream') and 'erklärst einer Person ein medizinisches Dokument' in system:
            calls.append(('explain', system, json.loads(body['messages'][1]['content'])))
            return explanation_stream()
        if body.get('stream'):
            calls.append(('stream', system, None))
            return stream_ok()
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            calls.append(('plan', system, json.loads(body['messages'][1]['content'])))
            return response(planned or plan(suchfrage='Wohin wende ich mich?'))
        calls.append(('select', system, None))
        return response(VERIFIED)
    return handle


def ask(client, headers, frage, dokumente=()):
    events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                      json={'frage': frage, 'dokumente': list(dokumente)}).text)
    return events, next(e['data'] for e in events if e['event'] == 'result')


def test_attached_befund_is_explained_from_its_own_text(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []
    fake = BefundKnowledge()
    with TestClient(app_with(fake, befund_handler(calls)), base_url='https://testserver') as client:
        headers = {**start(client), **USER}
        events, result = ask(client, headers, 'kannst du mir helfen bei einem befund den ich bekommen hab, ich '
                                              'verstehe den nicht ganz was da drinnen steht', [BEFUND])
        assert result['status'] == 'dokument'
        assert result['erklaerung']['text'].startswith('Das ist ein Ultraschallbefund')
        assert result['antwort'] == result['erklaerung']['text'] and result['quellen'] == []
        assert '1450' not in result['erklaerung']['text'] and result['wegweiser'] is None
        assert result['erklaerte_dokumente'] == [{'id': BEFUND, 'datei': 'befund.pdf', 'art': 'Bildgebungsbefund',
                                                  'datum': '2023-08-06'}]
        # No planner, no knowledge search, no quote selection: only the explanation call.
        assert [c[0] for c in calls] == ['explain']
        (doc,) = calls[0][2]['dokumente']
        assert 'Gallensteine' in doc['seiten'][0] and 'id' not in doc and 'datei' not in doc
        assert any(e['event'] == 'explanation_delta' for e in events)
        assert not any(e['event'] == 'sources' for e in events)
        assert ('text', 'u:jürgen@example.at', BEFUND) in fake.calls

        # Follow-up without attachment: "ihn" is the Befund explained before, shorter.
        _, again = ask(client, headers, 'kannst du ihn mir einfach kurz erklären')
        assert again['status'] == 'dokument' and again['erklaerte_dokumente'][0]['id'] == BEFUND
        assert [c[0] for c in calls] == ['explain', 'explain']
        assert 'höchstens 5 Sätze' in calls[1][1]


def test_medication_decision_about_a_befund_stays_refused(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []
    with TestClient(app_with(BefundKnowledge(), befund_handler(calls)), base_url='https://testserver') as client:
        headers = {**start(client), **USER}
        _, result = ask(client, headers, 'Soll ich laut meinem Befund das Medikament absetzen?', [BEFUND])
        assert result['status'] != 'dokument'
        assert 'explain' not in [c[0] for c in calls]


def test_planner_can_route_other_wording_to_the_explanation(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []
    handle = befund_handler(calls, plan(aktion='dokument', suchfrage='Worum geht es im Röntgen?'))
    with TestClient(app_with(BefundKnowledge(), handle), base_url='https://testserver') as client:
        headers = {**start(client), **USER}
        _, result = ask(client, headers, 'Worum geht es in dem Röntgen eigentlich?')
        assert [c[0] for c in calls] == ['plan', 'explain']
        assert 'aktion="dokument"' in calls[0][1]
        # The newest upload of the named type (imaging) is explained.
        assert result['status'] == 'dokument' and result['erklaerte_dokumente'][0]['id'] == BEFUND


def test_unreadable_document_gets_an_honest_answer(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []
    fake = BefundKnowledge({**BEFUND_TEXT, 'status': 'failed', 'seiten': []})
    with TestClient(app_with(fake, befund_handler(calls)), base_url='https://testserver') as client:
        headers = {**start(client), **USER}
        _, result = ask(client, headers, 'Was steht in meinem Befund?', [BEFUND])
        assert result['status'] == 'direkt' and 'nicht lesen' in result['antwort']
        assert calls == []
