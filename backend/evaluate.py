"""Evaluate search_knowledge using expected citations and optional verbatim quotes."""
import argparse
import asyncio
import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from backend.assistant import normalize
from backend.tool_service import ToolService


class ExpectedCitation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    citation:str=Field(min_length=1)
    quote:str|None=Field(default=None,min_length=1)


class TestQuestion(BaseModel):
    __test__=False
    model_config=ConfigDict(extra='forbid')
    id:str=Field(min_length=1)
    frage:str=Field(min_length=1,max_length=512)
    expected_citations:list[ExpectedCitation]=Field(min_length=1)


def load_questions(path:Path):
    cases=TypeAdapter(list[TestQuestion]).validate_python(yaml.safe_load(path.read_text(encoding='utf-8')))
    if not cases or len({c.id for c in cases})!=len(cases):
        raise ValueError('At least one question and unique IDs are required.')
    return cases


async def run_evaluation(service:ToolService,cases:list[TestQuestion],top_k:int=5):
    if not cases or not 1<=top_k<=10:
        raise ValueError('Questions and a top-k value between 1 and 10 are required.')
    results=[]
    for case in cases:
        result=await service.execute('search_knowledge',{'query':case.frage,'limit':top_k},record=False)
        if result.status!=200:
            raise ValueError('search_knowledge is unavailable or returned a contract error; no success rate computed.')
        if not any(s['state']=='searched' for s in result.payload['source_status'].values()):
            raise ValueError('No indexed source was actually searched; no success rate computed.')
        passages=result.payload['results']
        matches=[any(p['citation']==e.citation and
                     (e.quote is None or normalize(e.quote) in normalize(p['content']))
                     for p in passages) for e in case.expected_citations]
        results.append({'id':case.id,'gefunden':all(matches),'erwartete_zitate':matches,
            'treffer':[p['citation'] for p in passages],'partial':result.payload['partial']})
    matched=sum(r['gefunden'] for r in results)
    return {'gesamt':len(cases),'treffer':matched,'trefferquote':matched/len(cases),'top_k':top_k,
        'ergebnisse':results,'hinweis':'Alle erwarteten Quellenzitate und optionalen Textbelege müssen in search_knowledge vorkommen. Retrieval-Regressionstest, kein Nachweis generativer oder fachlicher Gesamtqualität.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fragen',type=Path,default=Path('wissen/testfragen.yaml'))
    parser.add_argument('--top-k',type=int,choices=range(1,11),default=5)
    parser.add_argument('--min-quote',type=float,default=1.0)
    args=parser.parse_args()
    if not 0<=args.min_quote<=1:parser.error('--min-quote must be between 0 and 1.')
    from backend.main import app
    try:
        report=asyncio.run(run_evaluation(app.state.tool_service,load_questions(args.fragen),args.top_k))
    except (OSError,ValueError,yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(0 if report['trefferquote']>=args.min_quote else 1)


if __name__=='__main__':main()
