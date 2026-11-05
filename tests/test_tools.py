import pytest
from fastapi.testclient import TestClient

from backend.knowledge import KnowledgeStore
from backend.main import create_app


def store_with_sources(tmp_path):
    store = KnowledgeStore(tmp_path / 'knowledge.sqlite')
    store.replace_document(document_id='reha', title='Antrag Rehabilitation', filename='reha.pdf',
                           sha256='a' * 64, pages=[
        (1, 'Antrag Rehabilitation. Zuständiger Sozialversicherungsträger: ÖGK. Zuständigkeit bei unselbständiger Beschäftigung.'),
        (2, 'Ärztliche Stellungnahme. Befunde als Beilage anschließen. Rehabilitation.')])
    return store


def call(client, name, arguments):
    response = client.post('/mcp', headers={'Accept': 'application/json, text/event-stream'}, json={
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': name, 'arguments': arguments}})
    assert response.status_code == 200
    return response.json()['result']


def test_new_tools_are_discoverable_and_have_precise_descriptions(tmp_path):
    with TestClient(create_app(store_with_sources(tmp_path))) as c:
        r = c.post('/mcp', headers={'Accept': 'application/json, text/event-stream'},
                   json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list', 'params': {}}).json()
        tools = {t['name']: t for t in r['result']['tools']}
        assert {'leistungen_suchen', 'zustaendigkeit_finden', 'antrag_vorbereiten', 'quellen_auflisten'} == set(tools)
        for name in tools:
            assert len(tools[name]['description']) > 80
            assert tools[name]['annotations']['readOnlyHint'] is True
            assert tools[name]['inputSchema'].get('additionalProperties') is False


def test_authorities_and_checklist_have_page_evidence_without_personal_fields(tmp_path):
    with TestClient(create_app(store_with_sources(tmp_path))) as c:
        authority = call(c, 'zustaendigkeit_finden', {'lebenssituation': 'Rehabilitation bei unselbständiger Beschäftigung'})
        assert not authority.get('isError', False)
        result = authority['structuredContent']
        assert any(t['name'] == 'ÖGK' for t in result['traeger'])
        assert all(t['beleg']['source']['page'] >= 1 for t in result['traeger'])
        checklist = call(c, 'antrag_vorbereiten', {'anliegen': 'Rehabilitation'})['structuredContent']
        assert checklist['formulare'][0]['source']['filename'] == 'reha.pdf'
        assert checklist['unterlagen'][0]['source']['page'] == 2
        assert 'familienname' not in str(checklist).lower()
        unknown = call(c, 'antrag_vorbereiten', {'anliegen': 'Quantenphysik'})['structuredContent']
        assert unknown['formulare'] == []
        assert unknown['offene_punkte']


def test_inventory_reports_unknown_data_date_honestly_and_validates_extra_args(tmp_path):
    with TestClient(create_app(store_with_sources(tmp_path))) as c:
        result = call(c, 'quellen_auflisten', {})['structuredContent']
        assert result['gesamt'] == 1
        assert result['quellen'][0]['filename'] == 'reha.pdf'
        assert result['quellen'][0]['datenstand'] is None
        assert result['quellen'][0]['importiert_am']
        assert call(c, 'quellen_auflisten', {'secret': 'x'})['isError'] is True
        assert call(c, 'antrag_vorbereiten', {'anliegen': '  '})['isError'] is True


@pytest.mark.parametrize('concern', ['Ich brauche einen Antrag auf Quantenphysik', 'Ich brauche den Antrag als PDF für Pflegegeld'])
def test_unrelated_request_does_not_match_generic_form_words(tmp_path, concern):
    with TestClient(create_app(store_with_sources(tmp_path))) as c:
        result = c.post('/api/v1/antrag', json={'anliegen': concern}).json()
        assert result['formulare'] == []
        assert result['unterlagen'] == []
        assert result['stellen'] == []
        assert result['offene_punkte']


def test_explicitly_negated_carrier_is_not_recommended(tmp_path):
    store = KnowledgeStore(tmp_path / 'knowledge.sqlite')
    store.replace_document(document_id='negation', title='Antrag Rehabilitation', filename='negation.pdf',
        sha256='b' * 64, pages=[(1, 'Für Rehabilitation ist die ÖGK nicht zuständig. Wenden Sie sich an die PVA.')])
    with TestClient(create_app(store)) as c:
        authority = c.post('/api/v1/zustaendigkeit', json={'lebenssituation':'Rehabilitation'}).json()
        assert [t['name'] for t in authority['traeger']] == ['Pensionsversicherung']
        application = c.post('/api/v1/antrag', json={'anliegen':'Rehabilitation'}).json()
        assert [t['name'] for t in application['stellen']] == ['Pensionsversicherung']
        assert all('nicht zuständig' not in t['beleg']['excerpt'] for t in application['stellen'])
