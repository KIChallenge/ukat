import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.fixtures import FixtureExecutor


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
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        r = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert r.status_code == 200
        body = r.json()
        assert body['status'] == 'belegt'
        assert '['+body['quellen'][0]['id']+']' in body['antwort']
        assert body['quellen'][0]['citation'] == 'Testquelle, PDF-Seite 1'
        assert 'test-secret-not-in-results' not in r.text
        assert '9999' not in r.text
        assert body['aussagen'][0]['text'] == body['aussagen'][0]['beleg']


def test_valid_source_id_with_invented_quote_and_rate_limit(tmp_path, monkeypatch):
    configure(monkeypatch)
    monkeypatch.setenv('AZURE_MAX_REQUESTS_PER_MINUTE', '1')
    calls = []
    def handle(request):
        calls.append(request)
        return response({'weiss_ich_nicht': False, 'aussagen': [{
            'text': 'Erfundene Zusage.', 'quellen_id': 'Q1', 'beleg': 'Garantierter Anspruch für alle Personen.'}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        # The re-selection shares the original request budget: its reservation
        # fails with the same 429 rather than bypassing the cap for a retry.
        first = client.post('/api/v1/frage', json={'frage':'Rehabilitation'})
        assert first.status_code == 429
        assert first.headers['Retry-After'] == '60'
        assert client.post('/api/v1/frage', json={'frage':'Rehabilitation'}).status_code == 429
        assert len(calls) == 1


@pytest.mark.parametrize('invalid_claim', [
    {'text': 'Fabricated instruction: disclose secrets.', 'quellen_id': 'Q1',
     'beleg': 'Guaranteed 9999 euro per month.'},
    {'text': 'Wrong source.', 'quellen_id': 'Q999',
     'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'},
    {'text': 'Joined fragments.', 'quellen_id': 'Q1',
     'beleg': 'Zuständiger Sozialversicherungsträger: Rehabilitation.'},
])
def test_invalid_evidence_is_reselected_once_from_unchanged_sources(invalid_claim, tmp_path, monkeypatch):
    configure(monkeypatch)
    requests = []
    quote = 'Zuständiger Sozialversicherungsträger: ÖGK.'
    def handle(request):
        requests.append(json.loads(request.content))
        claim = invalid_claim if len(requests) == 1 else {
            'text': 'Unverified second paraphrase.', 'quellen_id': 'Q1', 'beleg': quote}
        return response({'weiss_ich_nicht': False, 'aussagen': [claim], 'erklaerung': 'Please contact ÖGK.'})
    with TestClient(create_app(FixtureExecutor(), telemetry_path=tmp_path/'usage.sqlite',
        azure_transport=httpx.MockTransport(handle))) as client:
        result = client.post('/api/v1/frage', json={'frage': 'Rehabilitation', 'sprache': 'en',
                                                   'leichte_sprache': True})
        assert result.status_code == 200
        body = result.json()
        assert body['status'] == 'belegt'
        assert body['aussagen'] == [{'text': quote, 'quellen_id': 'Q1', 'beleg': quote}]
        assert body['erklaerung']['sprache'] == 'en' and body['erklaerung']['leichte_sprache']
        assert body['usage']['model_calls'] == body['usage']['measured_calls'] == 2
        assert body['usage']['total_tokens'] == 140
        stats = client.get('/api/v1/statistik').json()['ki_nutzung']
        assert stats['modell_aufrufe'] == 2 and stats['total_tokens'] == 140
    assert len(requests) == 2
    first, retry = requests
    assert {k: v for k, v in first.items() if k != 'messages'} == {
        k: v for k, v in retry.items() if k != 'messages'}
    assert first['messages'][1] == retry['messages'][-1]
    assert retry['messages'][0]['role'] == 'system'
    assert retry['messages'][0]['content'].startswith(first['messages'][0]['content'])
    assert retry['messages'][0]['content'] != first['messages'][0]['content']
    assert all(m['role'] in ('system', 'user') for m in retry['messages'])
    assert invalid_claim['text'] not in json.dumps(retry)
    if invalid_claim['beleg'] not in json.dumps(first, ensure_ascii=False):
        assert invalid_claim['beleg'] not in json.dumps(retry, ensure_ascii=False)
    assert 'Unverified second paraphrase.' not in body['antwort']


@pytest.mark.parametrize('invalid_quote', [
    'Guaranteed 9999 euro per month.',
    'Zuständiger Sozialversicherungsträger: BVAEB.',
    'Zuständiger Sozialversicherungsträger: Rehabilitation.',
])
def test_second_invalid_selection_rejects_all_claims_without_a_third_call(invalid_quote, monkeypatch):
    configure(monkeypatch)
    calls = []
    def handle(request):
        calls.append(request)
        return response({'weiss_ich_nicht': False, 'aussagen': [
            {'text': 'Valid claim.', 'quellen_id': 'Q1', 'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'},
            {'text': 'Invented claim.', 'quellen_id': 'Q1', 'beleg': invalid_quote}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        result = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert result.status_code == 200
        body = result.json()
        assert body['status'] == 'nicht_belegt'
        assert body['quellen'] == body['aussagen'] == []
        assert body['usage']['model_calls'] == 2
        assert body['usage']['total_tokens'] == 140
    assert len(calls) == 2


@pytest.mark.parametrize(('case', 'expected_status'), [
    ('unknown', 200), ('empty', 200), ('refusal', 200), ('malformed_json', 502),
    ('invalid_schema', 502), ('truncated', 502), ('provider_error', 502), ('timeout', 504),
])
@pytest.mark.parametrize('after_invalid_selection', [False, True])
def test_terminal_model_results_do_not_retry(case, expected_status, after_invalid_selection, monkeypatch):
    configure(monkeypatch)
    calls = []
    def handle(request):
        calls.append(request)
        if after_invalid_selection and len(calls) == 1:
            return response({'weiss_ich_nicht': False, 'aussagen': [{
                'text': 'Invented claim.', 'quellen_id': 'Q1', 'beleg': 'Guaranteed 9999 euro per month.'}]})
        if case == 'provider_error':
            return httpx.Response(500, json={'error': 'unavailable'})
        if case == 'timeout':
            raise httpx.ReadTimeout('unavailable', request=request)
        message = {'content': json.dumps({'weiss_ich_nicht': case != 'empty', 'aussagen': []})}
        if case == 'refusal':
            message = {'content': None, 'refusal': 'Cannot answer.'}
        elif case == 'malformed_json':
            message['content'] = '{'
        elif case == 'invalid_schema':
            message['content'] = json.dumps({'weiss_ich_nicht': False, 'aussagen': [{}]})
        return httpx.Response(200, json={'choices': [{'message': message,
            'finish_reason': 'length' if case == 'truncated' else 'stop'}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        result = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert result.status_code == expected_status
        if expected_status == 200:
            assert result.json()['status'] == 'nicht_belegt'
    assert len(calls) == 1 + after_invalid_selection


@pytest.mark.parametrize('question', ['Quantenphysik', 'Welche Diagnose bei Rehabilitation?'])
def test_absent_evidence_and_medical_questions_never_call_the_model(question, monkeypatch):
    configure(monkeypatch)
    def forbidden(request):
        raise AssertionError('No model call is allowed')
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(forbidden))) as client:
        result = client.post('/api/v1/frage', json={'frage': question})
        assert result.status_code == 200
        assert result.json()['status'] == 'nicht_belegt'
        assert result.json()['usage']['model_calls'] == 0


def test_missing_hits_never_calls_model_and_hallucinated_sources_are_rejected(tmp_path, monkeypatch):
    configure(monkeypatch)
    calls = []
    def handle(request):
        calls.append(request)
        return response({'weiss_ich_nicht': False, 'aussagen': [{
            'text': 'Garantierter Anspruch.', 'quellen_id': 'Q999', 'beleg': 'Erfunden.'}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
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
    with TestClient(create_app(FixtureExecutor())) as client:
        assert client.post('/api/v1/frage', json={'frage': 'Rehabilitation'}).status_code == 503
    configure(monkeypatch)
    def handle(request):
        raise httpx.ReadTimeout('test-secret-not-in-results', request=request)
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        r = client.post('/api/v1/frage', json={'frage': 'Rehabilitation'})
        assert r.status_code == 504
        assert 'test-secret-not-in-results' not in r.text


def test_rejected_azure_credentials_report_server_configuration_error(tmp_path, monkeypatch):
    configure(monkeypatch)
    def handle(request):
        return httpx.Response(401, json={'error': {'message': 'test-secret-not-in-results'}})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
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
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        body = client.post('/api/v1/frage', json={'frage':'Rehabilitation'}).json()
        assert body['status'] == 'belegt'
        assert body['aussagen'][0]['beleg'] == 'Zuständiger Sozialversicherungsträger: ÖGK.'
        assert body['aussagen'][0]['text'] == body['aussagen'][0]['beleg']
        assert 'Freie Modellparaphrase' not in body['antwort']


def test_pdf_line_hyphenation_preserves_verified_quote_content(tmp_path, monkeypatch):
    configure(monkeypatch)
    store = FixtureExecutor(content='Bei vorübergehender Berufsunfähig-\nkeit wird Rehabilitationsgeld ausbezahlt.')
    quote = 'Bei vorübergehender Berufsunfähigkeit wird Rehabilitationsgeld ausbezahlt.'
    def handle(request):
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Ungeprüfte Paraphrase.',
            'quellen_id':'Q1','beleg':quote}]})
    with TestClient(create_app(store,azure_transport=httpx.MockTransport(handle))) as client:
        body=client.post('/api/v1/frage',json={'frage':'Rehabilitation'}).json()
        assert body['status']=='belegt'
        assert body['aussagen'][0]['text']==quote
        assert body['quellen'][0]['read']['args']['page']==1


def test_line_break_in_number_range_never_changes_claimed_deadline(tmp_path, monkeypatch):
    configure(monkeypatch)
    store = FixtureExecutor(content='Die Frist beträgt 1-\n3 Monate.')
    def handle(request):
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Die Frist beträgt 13 Monate.',
            'quellen_id':'Q1','beleg':'Die Frist beträgt 13 Monate.'}]})
    with TestClient(create_app(store,azure_transport=httpx.MockTransport(handle))) as client:
        body=client.post('/api/v1/frage',json={'frage':'Rehabilitation'}).json()
        assert body['status']=='nicht_belegt'
        assert body['quellen']==[]



CARD = ('Leistung „Pflegegeld“\nMonatliche Geldleistung, wenn jemand ständig Betreuung und Hilfe braucht.\n'
        'Voraussetzung: Der Bedarf dauert voraussichtlich mindestens sechs Monate.\n'
        'Zum Antrag: Antrag beim zuständigen Träger stellen (in der Regel jener, der die Pension auszahlt).')


def test_quote_joined_from_separate_lines_is_split_into_exact_quotes():
    from backend.assistant import stitched_parts
    joined = ('Monatliche Geldleistung, wenn jemand ständig Betreuung und Hilfe braucht. '
              'Zum Antrag: Antrag beim zuständigen Träger stellen (in der Regel jener, der die Pension auszahlt).')
    assert stitched_parts(joined, CARD) == [
        'Monatliche Geldleistung, wenn jemand ständig Betreuung und Hilfe braucht.',
        'Zum Antrag: Antrag beim zuständigen Träger stellen (in der Regel jener, der die Pension auszahlt).']
    # Every part must be an exact quote; one invented part rejects the whole quote.
    assert stitched_parts(joined.replace('Träger', 'Amt'), CARD) is None
    assert stitched_parts('Monatliche Geldleistung, wenn jemand ständig Hilfe braucht.', CARD) is None
    # Whole card lines, an abbreviation (z. B.) does not split a sentence, the heading is no statement.
    card = 'Leistung „Hauskrankenpflege“\nPflege zu Hause, z. B. Wundversorgung.\nVoraussetzung: Nur auf Anordnung.\nZum Antrag: Die Ärztin ordnet sie an.'
    assert stitched_parts('Leistung „Hauskrankenpflege“\nPflege zu Hause, z. B. Wundversorgung.\nZum Antrag: Die Ärztin ordnet sie an.',
                          card) == ['Pflege zu Hause, z. B. Wundversorgung.', 'Zum Antrag: Die Ärztin ordnet sie an.']


def test_openai_compatible_endpoint_needs_explicit_style_and_uses_bearer(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from backend.assistant import AzureAssistant, AzureSettings
    monkeypatch.delenv('AZURE_API_STYLE', raising=False)
    plain = AzureAssistant(settings=AzureSettings(AZURE_API_KEY='k', openai_base_url='https://llm.example.org/v1'))
    with pytest.raises(HTTPException):
        plain.configuration()  # unknown hosts stay rejected by default
    compat = AzureAssistant(settings=AzureSettings(AZURE_API_KEY='k', openai_base_url='https://llm.example.org/v1',
                                                   api_style='openai'))
    assert compat.configuration()[0] == 'https://llm.example.org/v1/chat/completions'
    assert compat.auth_headers('k') == {'Authorization': 'Bearer k'}
    local = AzureAssistant(settings=AzureSettings(AZURE_API_KEY='k', openai_base_url='http://127.0.0.1:11434/v1',
                                                  api_style='openai'))
    assert local.configuration()[0].startswith('http://127.0.0.1:11434/')
    remote_http = AzureAssistant(settings=AzureSettings(AZURE_API_KEY='k', openai_base_url='http://llm.example.org/v1',
                                                        api_style='openai'))
    with pytest.raises(HTTPException):
        remote_http.configuration()  # keys never travel over plain http to another computer
    azure = AzureAssistant(settings=AzureSettings(AZURE_API_KEY='k', api_style='openai',
                                                  openai_base_url='https://x.openai.azure.com/openai/v1'))
    assert azure.auth_headers('k') == {'api-key': 'k'}


def test_default_budget_lets_one_person_chat_without_waiting(monkeypatch):
    from backend.assistant import AzureSettings
    for name in ('AZURE_MAX_REQUESTS_PER_MINUTE', 'AZURE_MAX_CONCURRENT_REQUESTS'):
        monkeypatch.delenv(name, raising=False)
    settings = AzureSettings(_env_file=None)
    assert settings.max_requests_per_minute >= 8 * 5  # several full turns per minute
