import asyncio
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
