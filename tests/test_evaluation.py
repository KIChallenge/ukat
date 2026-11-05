import asyncio
import json
import sys
import httpx
import pytest

from backend.main import create_app
from backend.evaluate import TestQuestion, ExpectedCitation, load_questions, run_evaluation
from tests.fixtures import FixtureExecutor


def test_evaluation_uses_search_contract_and_requires_citation_with_quote(tmp_path):
    executor=FixtureExecutor()
    app=create_app(executor,telemetry_path=tmp_path/'queries.sqlite')
    cases=[TestQuestion(id='ok',frage='Rehabilitation',expected_citations=[
        ExpectedCitation(citation='Testquelle, PDF-Seite 1',quote='Zuständiger Sozialversicherungsträger: ÖGK.')]),
        TestQuestion(id='wrong',frage='Rehabilitation',expected_citations=[
        ExpectedCitation(citation='Testquelle, PDF-Seite 99')])]
    report=asyncio.run(run_evaluation(app.state.tool_service,cases,top_k=5))
    assert report['treffer']==1 and report['trefferquote']==0.5
    assert executor.calls[0][0]=='search_knowledge'
    assert app.state.tool_service.telemetry.statistics()['gesamt']==0


def test_missing_runtime_or_empty_question_set_never_produces_success(tmp_path):
    path=tmp_path/'questions.yaml';path.write_text('[]')
    with pytest.raises(ValueError):load_questions(path)
    service=create_app(telemetry_path=tmp_path/'queries.sqlite').state.tool_service
    case=TestQuestion(id='x',frage='Pflegegeld',expected_citations=[ExpectedCitation(citation='§ 4 BPGG')])
    with pytest.raises(ValueError):asyncio.run(run_evaluation(service,[]))
    with pytest.raises(ValueError):asyncio.run(run_evaluation(service,[case]))


def test_empty_index_is_unavailable_even_if_tool_returns_http_200(tmp_path):
    from tests.fixtures import search_result
    def unindexed(name,args,**context):
        result=search_result(args['query'])
        result['results']=[]
        result['source_status']={k:{'state':'not_indexed','mode':'none','degraded':False}
                                  for k in result['source_status']}
        return result
    service=create_app(unindexed,telemetry_path=tmp_path/'queries.sqlite').state.tool_service
    case=TestQuestion(id='x',frage='Pflegegeld',expected_citations=[ExpectedCitation(citation='§ 4 BPGG')])
    with pytest.raises(ValueError):asyncio.run(run_evaluation(service,[case]))


def test_remote_evaluation_uses_public_rest_and_validates_sources():
    from backend.evaluate import run_remote_evaluation
    from tests.fixtures import search_result
    requests=[]
    def handle(request):
        requests.append(request)
        assert request.method=='POST'
        assert str(request.url)=='https://svagent.example/api/v1/tools/search_knowledge'
        assert json.loads(request.content)=={'query':'Rehabilitation','limit':6}
        assert 'authorization' not in request.headers
        return httpx.Response(200,json=search_result())
    case=TestQuestion(id='remote',frage='Rehabilitation',expected_citations=[
        ExpectedCitation(citation='Testquelle, PDF-Seite 1',quote='ÖGK')])
    report=asyncio.run(run_remote_evaluation('https://svagent.example',[case],6,
        transport=httpx.MockTransport(handle)))
    assert len(requests)==1 and report['trefferquote']==1.0
    assert report['remote_test'] is True and 'Testabfragen' in report['protokoll_hinweis']


@pytest.mark.parametrize('response',[
    httpx.Response(503,json={'diagnostic':'private-provider-details'}),
    httpx.Response(200,json={'results':[]}),
    httpx.Response(200,json={'error':{'code':'search_unavailable','message':'private-details','retryable':True}}),
])
def test_remote_evaluation_never_counts_invalid_or_failed_responses(response):
    from backend.evaluate import run_remote_evaluation
    case=TestQuestion(id='remote',frage='Rehabilitation',expected_citations=[
        ExpectedCitation(citation='Testquelle, PDF-Seite 1')])
    with pytest.raises(ValueError) as exc:
        asyncio.run(run_remote_evaluation('https://svagent.example',[case],6,
            transport=httpx.MockTransport(lambda _:response)))
    assert 'private' not in str(exc.value)


def test_remote_cli_does_not_import_local_app_or_open_an_index(tmp_path,monkeypatch,capsys):
    import backend.evaluate as module
    cases=tmp_path/'questions.yaml'
    cases.write_text('- id: remote\n  frage: Rehabilitation\n  expected_citations:\n  - citation: Testquelle\n')
    async def remote(base_url,questions,top_k):
        assert base_url=='https://svagent.example' and top_k==6 and len(questions)==1
        return {'trefferquote':1.0,'remote_test':True}
    monkeypatch.setattr(module,'run_remote_evaluation',remote)
    monkeypatch.setitem(sys.modules,'backend.main',None)
    monkeypatch.setattr(sys,'argv',['evaluate','--base-url','https://svagent.example',
        '--fragen',str(cases),'--top-k','6'])
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code==0 and json.loads(capsys.readouterr().out)['remote_test'] is True


@pytest.mark.parametrize('target',[
    'https://user:synthetic-secret@example／.com',
    'https://user:synthetic-secret@example.com',
])
def test_invalid_remote_urls_never_echo_embedded_credentials(target):
    from backend.evaluate import run_remote_evaluation
    with pytest.raises(ValueError) as exc:
        asyncio.run(run_remote_evaluation(target,[],6))
    assert 'synthetic-secret' not in str(exc.value)


def test_invalid_url_from_http_client_has_no_sensitive_diagnostic():
    from backend.evaluate import run_remote_evaluation
    def handle(_):
        raise httpx.InvalidURL('synthetic-secret-provider-diagnostic')
    case=TestQuestion(id='x',frage='Rehabilitation',expected_citations=[ExpectedCitation(citation='Testquelle')])
    with pytest.raises(ValueError) as exc:
        asyncio.run(run_remote_evaluation('https://svagent.example',[case],6,
            transport=httpx.MockTransport(handle)))
    assert 'synthetic-secret' not in str(exc.value)
