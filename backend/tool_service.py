"""One validated dispatcher for MCP, REST, Azure and evaluation."""
import asyncio
import inspect
import json
import logging
import sqlite3
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool

from backend.contracts import ContractRegistry, ContractViolation
from backend.privacy import topic_summary
from backend.runtime import RuntimeUnavailable, ToolUnavailable
from backend.telemetry import Telemetry

ERRORS = {
    'invalid_arguments':(400,False,'Arguments do not match the tool contract.'),
    'not_found':(404,False,'The requested item was not found.'),
    'search_unavailable':(503,True,'Knowledge search is currently unavailable.'),
    'deadline_exceeded':(504,True,'The tool deadline was exceeded.'),
    'result_budget_exceeded':(503,False,'The result exceeds the output budget.'),
    'extraction_pending':(409,True,'Document extraction is pending.'),
    'extraction_failed':(422,False,'Document extraction failed.'),
    'unsupported_document':(415,False,'This document type is not supported.'),
    'internal_error':(500,False,'The tool could not be executed.'),
}


@dataclass
class ToolOutcome:
    payload: dict
    status: int = 200


def failure(code):
    status,retryable,message=ERRORS[code]
    return ToolOutcome({'error':{'code':code,'message':message,'retryable':retryable}},status)


class ToolService:
    def __init__(self, registry: ContractRegistry, executor, telemetry: Telemetry,
                 *, output_bytes=8192, timeout_seconds=30):
        self.registry,self.executor,self.telemetry=registry,executor,telemetry
        self.output_bytes,self.timeout_seconds=output_bytes,timeout_seconds

    async def execute(self, name, arguments, *, account_id=None, record=True):
        if name not in self.registry.tools:
            return failure('not_found')
        tool=self.registry.tools[name]
        if tool['privacy']=='private' and account_id is None:
            return ToolOutcome({'error':{'code':'not_found','message':'Authentication is required.','retryable':False}},401)
        try:
            arguments=self.registry.validate_request(name,arguments)
        except ContractViolation:
            return failure('invalid_arguments')
        async def invoke():
            result=await run_in_threadpool(self.executor,name,arguments,account_id=account_id)
            return await result if inspect.isawaitable(result) else result
        try:
            payload=await asyncio.wait_for(invoke(),timeout=self.timeout_seconds)
            self.registry.validate_response(name,payload)
            if 'error' in payload:
                # Provider/SQL diagnostics in a library error must never reach clients.
                return failure(payload['error']['code'])
            if len(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8')) > self.output_bytes:
                return failure('result_budget_exceeded')
        except ToolUnavailable:
            return ToolOutcome({'error':{'code':'not_found','message':'This tool is not available in the current knowledge service.','retryable':False}},404)
        except RuntimeUnavailable:
            return failure('search_unavailable' if name=='search_knowledge' else 'internal_error')
        except TimeoutError:
            return failure('deadline_exceeded')
        except Exception:
            return failure('internal_error')
        if record:
            topic={'read_law_section':'recht','read_source_page':'wissen','list_benefits':'leistungen',
                'get_benefit':'leistungen','lookup_medication':'medikamente','list_forms':'formulare',
                'get_form':'formulare','prefill_form':'formulare','get_profile':'profil','update_profile':'profil',
                'list_documents':'dokumente','extract_document_facts':'dokumente'}.get(name,'wissen')
            if name=='search_knowledge':
                topic=topic_summary(arguments['query'])[0]
            # Private tools: never inspect values/filled/profile fields even for counts.
            count_field={'search_knowledge':'results','list_benefits':'benefits','list_forms':'forms','lookup_medication':'items','list_sources':'sources'}.get(name)
            count=len(payload[count_field]) if count_field else 1
            try:
                self.telemetry.record(name,topic,count)
            except sqlite3.Error:
                logging.getLogger(__name__).warning('Anonymous tool telemetry is unavailable.')
        return ToolOutcome(payload)
