import json

from fastapi.testclient import TestClient

from backend.main import create_app
from tests.fixtures import FixtureExecutor
from tests.test_tools import call


def test_no_questions_form_arguments_values_or_accounts_are_logged(tmp_path,monkeypatch):
    monkeypatch.setenv('SV_PRIVATE_TOOL_TOKEN','private-test-token')
    monkeypatch.setenv('SV_PRIVATE_ACCOUNT_ID','private-account-never-log')
    path=tmp_path/'queries.sqlite'
    with TestClient(create_app(FixtureExecutor(),telemetry_path=path)) as client:
        client.post('/v1/tools/search_knowledge',json={'query':'Anna Müller 1234010190 01.01.1990 Rehabilitation'})
        args={'form_id':'pva_pflegegeld','draft_id':'d_abcdef','values':[
            {'key':'person.family_name','value':'SecretSurnameFromForm','origin':'user_stated'}]}
        result=call(client,'prefill_form',args,'Bearer private-test-token')
        assert not result['isError']
        client.post('/v1/tools/search_knowledge',json={'query':'Quantenphysik'})
        stats=client.get('/api/v1/statistik').json()
        assert stats['gesamt']==3 and stats['ohne_treffer']==1
        assert stats['wissensluecken'][0]['tool_name']=='search_knowledge'
        assert stats['letzte_abfragen'][1]['tool_name']=='prefill_form'
        assert stats['letzte_abfragen'][1]['thema']=='formulare'
        raw=path.read_bytes()+json.dumps(stats,ensure_ascii=False).encode()
        for value in ['Anna','Müller','1234010190','01.01.1990','SecretSurnameFromForm','person.family_name',
                      'pva_pflegegeld','d_abcdef','private-test-token','private-account-never-log','Quantenphysik']:
            assert value.encode() not in raw
        assert 'frage_kurz' not in stats['letzte_abfragen'][0]


def test_failed_runtime_does_not_create_false_knowledge_gaps(tmp_path):
    with TestClient(create_app(telemetry_path=tmp_path/'queries.sqlite')) as client:
        assert client.post('/v1/tools/search_knowledge',json={'query':'Pflegegeld'}).status_code==503
        assert client.get('/api/v1/statistik').json()['gesamt']==0
