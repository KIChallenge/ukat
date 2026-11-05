import json

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.contracts import ContractRegistry
from tests.fixtures import FixtureExecutor


def call(client, name, arguments, authorization=None):
    headers = {'Accept':'application/json, text/event-stream'}
    if authorization: headers['Authorization'] = authorization
    response = client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'tools/call',
        'params':{'name':name,'arguments':arguments}})
    assert response.status_code == 200
    return response.json()['result']


def test_exactly_samuels_14_english_tools_are_registered(tmp_path):
    with TestClient(create_app(FixtureExecutor(),telemetry_path=tmp_path/'log.sqlite')) as c:
        response=c.post('/mcp',headers={'Accept':'application/json, text/event-stream'},
            json={'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}}).json()
        tools={t['name']:t for t in response['result']['tools']}
        registry=ContractRegistry()
        assert set(tools)==set(registry.tools)
        assert len(tools)==14
        assert 'leistungen_suchen' not in tools
        for name,tool in tools.items():
            assert tool['description']==registry.tools[name]['description']
            assert tool['inputSchema']['additionalProperties'] is False
        assert tools['prefill_form']['annotations']['readOnlyHint'] is False
        assert tools['update_profile']['annotations']['readOnlyHint'] is False
        assert tools['search_knowledge']['annotations']['readOnlyHint'] is True
        paths=c.get('/openapi.json').json()['paths']
        assert all('/api/v1/tools/'+name in paths for name in tools)


def test_rest_mcp_results_and_contract_failures_match(tmp_path):
    executor=FixtureExecutor()
    with TestClient(create_app(executor,telemetry_path=tmp_path/'log.sqlite')) as c:
        rest=c.post('/v1/tools/search_knowledge',json={'query':'  Rehabilitation  '})
        mcp=call(c,'search_knowledge',{'query':'  Rehabilitation  '})
        assert rest.status_code==200 and rest.json()==mcp['structuredContent']
        assert executor.calls[0][1]['query']=='Rehabilitation'
        for args in [{'query':' '},{'query':'ä'*257},{'query':'Reha','limit':1.0},
                     {'query':'Reha','unknown':'secret-private-value'}]:
            error=c.post('/v1/tools/search_knowledge',json=args)
            assert error.status_code==400
            assert error.json()['error']['code']=='invalid_arguments'
            assert 'secret-private-value' not in error.text
            assert call(c,'search_knowledge',args)['isError'] is True
        assert c.post('/api/v1/leistungen/suche',json={'query':'Reha'}).status_code==404


def test_private_tool_requires_server_side_auth_context(tmp_path,monkeypatch):
    monkeypatch.setenv('SV_PRIVATE_TOOL_TOKEN','private-test-token')
    monkeypatch.setenv('SV_PRIVATE_ACCOUNT_ID','synthetic-account')
    executor=FixtureExecutor()
    with TestClient(create_app(executor,telemetry_path=tmp_path/'log.sqlite')) as c:
        args={'form_id':'pva_pflegegeld'}
        assert c.post('/v1/tools/prefill_form',json=args).status_code==401
        assert call(c,'prefill_form',args)['isError'] is True
        assert not executor.calls
        response=c.post('/v1/tools/prefill_form',json=args,headers={'Authorization':'Bearer private-test-token'})
        assert response.status_code==200
        assert executor.calls[-1][2]=='synthetic-account'
        result=call(c,'prefill_form',args,'Bearer private-test-token')
        assert result['isError'] is False
        assert executor.calls[-1][2]=='synthetic-account'


def test_missing_runtime_and_provider_failures_are_visible_and_sanitized(tmp_path):
    with TestClient(create_app(telemetry_path=tmp_path/'missing.sqlite')) as c:
        assert c.get('/health').json()['knowledge_ready'] is False
        assert c.post('/v1/tools/search_knowledge',json={'query':'Reha'}).status_code==503
    def failing(*args,**kwargs):
        raise RuntimeError('private-token https://secret.example sql internal')
    with TestClient(create_app(failing,telemetry_path=tmp_path/'failed.sqlite')) as c:
        response=c.post('/v1/tools/search_knowledge',json={'query':'Reha'})
        assert response.status_code==500
        assert 'private-token' not in response.text and 'secret.example' not in response.text
