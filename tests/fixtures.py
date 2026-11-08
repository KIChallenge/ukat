"""Explicit synthetic executors; never used as application defaults."""
import copy
import json
from pathlib import Path

EXAMPLES = json.loads(Path('knowledge/contracts/sv-lotse-tools.examples.json').read_text(encoding='utf-8'))


def search_result(query='Rehabilitation', content='Zuständiger Sozialversicherungsträger: ÖGK. Rehabilitation.'):
    known = not any(w in query.lower() for w in ('quanten','mars','marsbewohner'))
    passage = {'source_type':'guide','title':'Testquelle Rehabilitation','citation':'Testquelle, PDF-Seite 1',
        'region':'at','insurers':[], 'content':content,'offset':0,'next_offset':None,
        'total_chars':len(content),'content_complete':True,'match':'keyword',
        'read':{'tool':'read_source_page','args':{'source_id':'oegk_serviceratgeber_2026','page':1}}}
    states = {s:{'state':'not_indexed','mode':'none','degraded':False}
              for s in ('benefit','law','guide','fee_schedule','eko','form')}
    states['guide'] = {'state':'searched','mode':'keyword','degraded':False}
    return {'version':1,'results':[passage] if known else [],'limits':{'results':6},
        'applied_filters':{'source_types':list(states),'scope':'core'},'source_status':states,
        'partial':False,'truncated':False}


class FixtureExecutor:
    def __init__(self, content=None):
        self.content = content
        self.calls = []

    def __call__(self, name, arguments, *, account_id=None):
        self.calls.append((name, copy.deepcopy(arguments), account_id))
        if name == 'search_knowledge':
            return search_result(arguments['query'], **({'content':self.content} if self.content else {}))
        for case in EXAMPLES['response_cases']:
            if case['tool'] == name and 'error' not in case['output']:
                return copy.deepcopy(case['output'])
        return {'error':{'code':'not_found','message':'Not found.','retryable':False}}
