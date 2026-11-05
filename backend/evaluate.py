"""Evaluate search_knowledge using expected citations and optional verbatim quotes."""
import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import urlparse

import httpx
import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from backend.assistant import normalize
from backend.contracts import ContractRegistry, ContractViolation
from backend.tool_service import ToolService, ToolOutcome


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


class RemoteSearchService:
    """Public REST search only. Does not create a local app or open Qdrant."""
    def __init__(self,base_url,client):
        try:
            url=urlparse(base_url)
            _=url.port
        except ValueError:
            raise ValueError('Remote URL is invalid; no request sent.') from None
        if (url.scheme not in ('http','https') or not url.hostname or url.username or url.password
            or url.query or url.fragment or (url.scheme=='http' and url.hostname not in ('localhost','127.0.0.1','::1'))):
            raise ValueError('Remote URL requires HTTPS (HTTP allowed only on loopback), without credentials/query/fragment.')
        self.endpoint=base_url.rstrip('/')+'/api/v1/tools/search_knowledge'
        self.client=client
        self.registry=ContractRegistry()

    async def execute(self,name,arguments,*,record=False):
        if name!='search_knowledge':
            raise ValueError('Remote evaluation supports public search_knowledge only.')
        try:
            arguments=self.registry.validate_request(name,arguments)
            response=await self.client.post(self.endpoint,json=arguments)
            if response.status_code!=200:
                raise ValueError(f'Remote search failed (HTTP {response.status_code}); no success rate computed.')
            try:
                payload=response.json()
            except ValueError:
                raise ValueError('Remote search returned invalid JSON; no success rate computed.') from None
            self.registry.validate_response(name,payload)
            if 'error' in payload:
                raise ValueError('Remote search returned a tool error; no success rate computed.')
        except (httpx.HTTPError,httpx.InvalidURL):
            raise ValueError('Remote search request failed; no success rate computed.') from None
        except ContractViolation:
            raise ValueError('Remote search request/response violates the tool contract; no success rate computed.') from None
        except (TypeError,KeyError):
            raise ValueError('Remote search returned an invalid result; no success rate computed.') from None
        return ToolOutcome(payload)


async def run_remote_evaluation(base_url,cases,top_k=5,*,transport=None):
    async with httpx.AsyncClient(timeout=40,follow_redirects=False,transport=transport) as client:
        service=RemoteSearchService(base_url,client)
        report=await run_evaluation(service,cases,top_k)
    report.update(remote_test=True,
        protokoll_hinweis='Diese REST-Testabfragen werden serverseitig als normale anonyme Toolaufrufe protokolliert; keine echten Endnutzerzahlen.')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fragen',type=Path,default=Path('wissen/testfragen.yaml'))
    parser.add_argument('--top-k',type=int,choices=range(1,11),default=5)
    parser.add_argument('--min-quote',type=float,default=1.0)
    parser.add_argument('--base-url',help='Public backend base URL; omitting it uses a separate local index.')
    args=parser.parse_args()
    if not 0<=args.min_quote<=1:parser.error('--min-quote must be between 0 and 1.')
    try:
        cases=load_questions(args.fragen)
        if args.base_url:
            report=asyncio.run(run_remote_evaluation(args.base_url,cases,args.top_k))
        else:
            from backend.main import app
            try:
                report=asyncio.run(run_evaluation(app.state.tool_service,cases,args.top_k))
            finally:
                close=getattr(app.state.tool_service.executor,'close',None)
                if close is not None:close()
    except (OSError,ValueError,yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(0 if report['trefferquote']>=args.min_quote else 1)


if __name__=='__main__':main()
