import json

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.test_tools import store_with_sources


def configure(monkeypatch):
    monkeypatch.setenv('AZURE_API_KEY', 'test-secret-not-in-results')
    monkeypatch.setenv('AZURE_OPENAI_BASE_URL', 'https://unit.openai.azure.com/openai/v1/')
    monkeypatch.setenv('AZURE_OPENAI_MODEL', 'gpt-5-4-mini')


def response(content):
    return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(content)},
                                                'finish_reason': 'stop'}], 'usage': {'total_tokens': 70}})


def test_answer_contains_only_real_citations_and_verified_quotes(tmp_path, monkeypatch):
    configure(monkeypatch)
    def handle(request):
        assert request.url.path == '/openai/v1/chat/completions'
        body = json.loads(request.content)
        assert body['response_format']['type'] == 'json_schema'
        assert body['model'] == 'gpt-5-4-mini'
        assert 'test-secret-not-in-results' not in str(body)
        sources = json.loads(body['messages'][1]['content'])['quellen']
        source_id = next(s['id'] for s in sources if 'Zuständiger Sozialversicherungsträger: ÖGK.' in s['excerpt'])
        return response({'weiss_ich_nicht': False, 'aussagen': [{
            'text': 'Unbelegte Zusage: garantiert 9999 Euro.', 'quellen_id': source_id,
            'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(store_with_sources(tmp_path), azure_transport=httpx.MockTransport(handle))) as client:
        r = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert r.status_code == 200
        body = r.json()
        assert body['status'] == 'belegt'
        assert '['+body['quellen'][0]['id']+']' in body['antwort']
        assert body['quellen'][0]['source']['filename'] == 'reha.pdf'
        assert 'test-secret-not-in-results' not in r.text
        assert '9999' not in r.text
        assert body['aussagen'][0]['text'] == body['aussagen'][0]['beleg']


def test_valid_source_id_with_invented_quote_and_rate_limit(tmp_path, monkeypatch):
    configure(monkeypatch)
    monkeypatch.setenv('AZURE_MAX_REQUESTS_PER_MINUTE', '1')
    def handle(request):
        return response({'weiss_ich_nicht': False, 'aussagen': [{
            'text': 'Erfundene Zusage.', 'quellen_id': 'Q1', 'beleg': 'Garantierter Anspruch für alle Personen.'}]})
    with TestClient(create_app(store_with_sources(tmp_path), azure_transport=httpx.MockTransport(handle))) as client:
        assert client.post('/api/v1/frage', json={'frage':'Rehabilitation'}).json()['status'] == 'nicht_belegt'
        assert client.post('/api/v1/frage', json={'frage':'Rehabilitation'}).status_code == 429


def test_missing_hits_never_calls_model_and_hallucinated_sources_are_rejected(tmp_path, monkeypatch):
    configure(monkeypatch)
    calls = []
    def handle(request):
        calls.append(request)
        return response({'weiss_ich_nicht': False, 'aussagen': [{
            'text': 'Garantierter Anspruch.', 'quellen_id': 'Q999', 'beleg': 'Erfunden.'}]})
    with TestClient(create_app(store_with_sources(tmp_path), azure_transport=httpx.MockTransport(handle))) as client:
        unknown = client.post('/api/v1/frage', json={'frage': 'Quantenphysik'}).json()
        assert unknown['status'] == 'nicht_belegt'
        assert 'weiß ich nicht' in unknown['antwort']
        assert calls == []
        forged = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'}).json()
        assert forged['status'] == 'nicht_belegt'
        assert forged['quellen'] == []


def test_timeout_and_missing_configuration_never_expose_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv('AZURE_API_KEY', raising=False)
    monkeypatch.delenv('AZURE_OPENAI_BASE_URL', raising=False)
    with TestClient(create_app(store_with_sources(tmp_path))) as client:
        assert client.post('/api/v1/frage', json={'frage': 'Rehabilitation'}).status_code == 503
    configure(monkeypatch)
    def handle(request):
        raise httpx.ReadTimeout('test-secret-not-in-results', request=request)
    with TestClient(create_app(store_with_sources(tmp_path), azure_transport=httpx.MockTransport(handle))) as client:
        r = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert r.status_code == 504
        assert 'test-secret-not-in-results' not in r.text


def test_rejected_azure_credentials_report_server_configuration_error(tmp_path, monkeypatch):
    configure(monkeypatch)
    def handle(request):
        return httpx.Response(401, json={'error': {'message': 'test-secret-not-in-results'}})
    with TestClient(create_app(store_with_sources(tmp_path), azure_transport=httpx.MockTransport(handle))) as client:
        result = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert result.status_code == 503
        assert 'test-secret-not-in-results' not in result.text


def test_typographic_quote_wrappers_do_not_reject_real_evidence(tmp_path, monkeypatch):
    configure(monkeypatch)
    def handle(request):
        sources = json.loads(json.loads(request.content)['messages'][1]['content'])['quellen']
        source_id = next(s['id'] for s in sources if 'Zuständiger Sozialversicherungsträger: ÖGK.' in s['excerpt'])
        return response({'weiss_ich_nicht': False, 'aussagen': [{
            'text': 'Freie Modellparaphrase wird nicht veröffentlicht.', 'quellen_id': source_id,
            'beleg': '„Zuständiger Sozialversicherungsträger: ÖGK.“'}]})
    with TestClient(create_app(store_with_sources(tmp_path), azure_transport=httpx.MockTransport(handle))) as client:
        body = client.post('/api/v1/frage', json={'frage':'Rehabilitation'}).json()
        assert body['status'] == 'belegt'
        assert body['aussagen'][0]['beleg'] == 'Zuständiger Sozialversicherungsträger: ÖGK.'
        assert body['aussagen'][0]['text'] == body['aussagen'][0]['beleg']
        assert 'Freie Modellparaphrase' not in body['antwort']


def test_pdf_line_hyphenation_preserves_verified_quote_content(tmp_path, monkeypatch):
    configure(monkeypatch)
    store = store_with_sources(tmp_path)
    store.replace_document(document_id='reha',title='Rehabilitation',filename='reha.pdf',sha256='a'*64,
        pages=[(1,'Bei vorübergehender Berufsunfähig-\nkeit wird Rehabilitationsgeld ausbezahlt.')])
    quote = 'Bei vorübergehender Berufsunfähigkeit wird Rehabilitationsgeld ausbezahlt.'
    def handle(request):
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Ungeprüfte Paraphrase.',
            'quellen_id':'Q1','beleg':quote}]})
    with TestClient(create_app(store,azure_transport=httpx.MockTransport(handle))) as client:
        body=client.post('/api/v1/frage',json={'frage':'Rehabilitation'}).json()
        assert body['status']=='belegt'
        assert body['aussagen'][0]['text']==quote
        assert body['quellen'][0]['source']['page']==1


def test_line_break_in_number_range_never_changes_claimed_deadline(tmp_path, monkeypatch):
    configure(monkeypatch)
    store = store_with_sources(tmp_path)
    store.replace_document(document_id='reha',title='Rehabilitation',filename='reha.pdf',sha256='a'*64,
        pages=[(1,'Die Frist beträgt 1-\n3 Monate.')])
    def handle(request):
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Die Frist beträgt 13 Monate.',
            'quellen_id':'Q1','beleg':'Die Frist beträgt 13 Monate.'}]})
    with TestClient(create_app(store,azure_transport=httpx.MockTransport(handle))) as client:
        body=client.post('/api/v1/frage',json={'frage':'Rehabilitation'}).json()
        assert body['status']=='nicht_belegt'
        assert body['quellen']==[]
