import asyncio
import json
from contextlib import aclosing

import httpx
import pytest
from fastapi import HTTPException

from backend.assistant import AzureAssistant, AzureSettings
from backend.models import AnswerClaim, AnswerResponse, AnswerSource
from backend.usage import UsageMeter


def event(delta=None, finish=None, *, usage=None, choices=True):
    payload = {'choices': [{'index': 0, 'delta': delta or {}, 'finish_reason': finish}] if choices else [],
               'usage': usage}
    return ('data: '+json.dumps(payload, ensure_ascii=False)+'\n\n').encode()


DONE = b'data: [DONE]\n\n'
USAGE = {'prompt_tokens': 20, 'completion_tokens': 5, 'total_tokens': 25,
         'prompt_tokens_details': {'cached_tokens': 2}}


class Wire(httpx.AsyncByteStream):
    def __init__(self, parts):
        self.parts, self.read, self.closed = parts, 0, False

    async def __aiter__(self):
        for part in self.parts:
            self.read += 1
            yield part

    async def aclose(self):
        self.closed = True


def assistant(wire, *, status=200, limit=10):
    def handle(request):
        body = json.loads(request.content)
        assert body['stream'] is True
        assert body['stream_options']['include_usage'] is True
        assert body['n'] == 1 and body['store'] is False
        return httpx.Response(status, stream=wire, headers={'content-type': 'text/event-stream'})
    settings = AzureSettings(AZURE_API_KEY='stream-test-secret', openai_base_url='https://unit.openai.azure.com/openai/v1',
                             max_requests_per_minute=limit)
    return AzureAssistant(settings=settings, transport=httpx.MockTransport(handle))


async def collect(svc, meter=None):
    return [s async for s in svc.stream_complete({'model': 'gpt-5-4-mini', 'messages': []}, meter)]


def test_real_deltas_arrive_before_provider_finishes_and_usage_is_measured():
    async def run():
        wire = Wire([event({'content': 'Hallo '}), event({'content': 'Welt'}), event(finish='stop'),
                     event(usage=USAGE, choices=False), DONE])
        svc, meter = assistant(wire), UsageMeter()
        async with aclosing(svc.stream_complete({'messages': []}, meter)) as stream:
            assert await anext(stream) == 'Hallo '
            assert wire.read == 1  # no buffering of the entire Azure response
            assert [s async for s in stream] == ['Welt']
        assert wire.closed
        assert meter.summary().total_tokens == 25
        assert meter.summary().cached_prompt_tokens == 2
    asyncio.run(run())


@pytest.mark.parametrize('parts', [
    [event({'content': 'partial'})],
    [event({'content': 'partial'}), event(finish='stop')],
    [event({'content': 'partial'}), DONE],
    [event({'content': 'partial'}), event(finish='length'), DONE],
    [event({'tool_calls': [{'index': 0, 'function': {'name': 'prefill_form'}}]}), DONE],
    [event({'function_call': {'name': 'legacy'}}), DONE],
    [event({'refusal': 'stream-test-secret'}), event(finish='stop'), DONE],
    [event({'content': 'x'*4001}), event(finish='stop'), DONE],
    [b'data: '+b'x'*40000+b'\n\n'],
    [b'data: {"error":{"message":"stream-test-secret"}}\n\n'],
    [event({'content': 'safe'}), event(finish='stop'), event({'content': 'late'}), DONE],
    [event({'content': ' '}), event(finish='stop'), DONE],
    [b'data: []\n\n'],
    [b'data: {"choices":[null]}\n\n'],
    [b'data: {"choices":[{"index":1,"delta":{"content":"bad"}}]}\n\n'],
    [event(usage=USAGE, choices=False), DONE],
    [event({'audio': {'data': 'not plain text'}}), DONE],
    [b':'+b'x'*1000+b'\n\n']*132,
    [event({'role': 'assistant'})]*513,
])
def test_incomplete_refused_tool_or_oversized_streams_are_sanitized(parts):
    async def run():
        wire, meter = Wire(parts), UsageMeter()
        with pytest.raises(HTTPException) as exc:
            await collect(assistant(wire), meter)
        assert exc.value.status_code == 502
        assert 'stream-test-secret' not in str(exc.value.detail)
        assert wire.closed
        assert meter.summary().model_calls == 1
        assert meter.summary().total_tokens is None
    asyncio.run(run())


def test_sse_parser_handles_split_utf8_crlf_comments_and_usage_without_choices():
    async def run():
        raw = b': keepalive\r\n\r\n'+event({'role': 'assistant', 'content': 'ÖGK'}).replace(b'\n', b'\r\n')
        raw += event(finish='stop')+event(usage=USAGE, choices=False)+DONE
        wire = Wire([raw[i:i+1] for i in range(len(raw))])
        meter = UsageMeter()
        assert ''.join(await collect(assistant(wire), meter)) == 'ÖGK'
        assert meter.summary().total_tokens == 25
    asyncio.run(run())


def test_missing_usage_remains_unknown_and_rate_limit_is_shared_with_complete():
    async def run():
        svc = assistant(Wire([event({'content': 'Text'}), event(finish='stop'), DONE]), limit=1)
        meter = UsageMeter()
        assert await collect(svc, meter) == ['Text']
        assert meter.summary().measured_calls == 0 and meter.summary().total_tokens is None
        with pytest.raises(HTTPException) as exc:
            await svc.complete({'messages': []})
        assert exc.value.status_code == 429
    asyncio.run(run())


@pytest.mark.parametrize('status,expected', [(401,503), (403,503), (429,502), (500,502)])
def test_provider_error_statuses_do_not_expose_azure_details(status, expected):
    async def run():
        wire = Wire([b'stream-test-secret'])
        with pytest.raises(HTTPException) as exc:
            await collect(assistant(wire, status=status))
        assert exc.value.status_code == expected
        assert 'stream-test-secret' not in str(exc.value.detail)
        assert wire.closed
    asyncio.run(run())


def test_closing_stream_early_releases_response_and_shared_slot():
    async def run():
        wire = Wire([event({'content': 'one'}), event({'content': 'two'})])
        svc = assistant(wire)
        async with aclosing(svc.stream_complete({'messages': []})) as stream:
            assert await anext(stream) == 'one'
            assert svc.gate.active == 1
        assert wire.closed and svc.gate.active == 0
    asyncio.run(run())


def test_stream_waits_for_same_slots_as_non_stream_calls():
    from contextlib import AsyncExitStack
    async def run():
        wire = Wire([event({'content': 'ok'}), event(finish='stop'), DONE])
        svc = assistant(wire)
        svc.gate.concurrency = 2
        held = AsyncExitStack()
        await held.enter_async_context(svc.gate.slot())
        await held.enter_async_context(svc.gate.slot())
        pending = asyncio.create_task(collect(svc))
        await asyncio.sleep(0)
        assert not pending.done() and wire.read == 0
        await held.aclose()
        assert await pending == ['ok']
        assert svc.gate.active == 0
    asyncio.run(run())


def test_cancelled_network_read_closes_response_and_keeps_missing_usage_unknown():
    async def run():
        waiting = asyncio.Event()
        class Blocking(Wire):
            async def __aiter__(self):
                yield event({'content': 'provisional'})
                waiting.set()
                await asyncio.Event().wait()
        wire, meter = Blocking([]), UsageMeter()
        svc = assistant(wire)
        stream = svc.stream_complete({'messages': []}, meter)
        assert await anext(stream) == 'provisional'
        pending = asyncio.create_task(anext(stream))
        await waiting.wait()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert wire.closed and svc.gate.active == 0
        assert meter.summary().total_tokens is None
    asyncio.run(run())


def test_stream_has_total_deadline_even_when_provider_keeps_sending_comments():
    async def run():
        class Trickle(Wire):
            async def __aiter__(self):
                while True:
                    yield b': keepalive\n\n'
                    await asyncio.sleep(.01)
        wire = Trickle([])
        svc = assistant(wire)
        svc.settings.timeout_seconds = 1
        with pytest.raises(HTTPException) as exc:
            await collect(svc)
        assert exc.value.status_code == 504 and wire.closed
        assert svc.gate.active == 0
    asyncio.run(run())


def test_stream_explanation_uses_only_checked_quotes_and_labels_it_as_paraphrase():
    from backend.streaming import stream_explanation
    async def run():
        quote = 'Der Pflegebedarf dauert mindestens sechs Monate.'
        answer = AnswerResponse(status='belegt', antwort='UNTRUSTED FINAL TEXT', quellen=[AnswerSource(
            id='Q1', title='Pflegegeld', excerpt=quote, citation='§ 4 BPGG', read={})],
            aussagen=[AnswerClaim(text='UNTRUSTED CLAIM TEXT', quellen_id='Q1', beleg=quote)])
        seen = []
        class Spy:
            settings = AzureSettings()
            async def stream_complete(self, body, usage_meter=None):
                seen.append(body)
                yield 'You may check the requirements.'
        chunks = [s async for s in stream_explanation(Spy(), 'What next?', answer, meter=UsageMeter(),
                                                    sprache='en', leichte_sprache=True)]
        assert chunks == ['You may check the requirements.']
        raw = json.dumps(seen[0], ensure_ascii=False)
        assert quote in raw and '§ 4 BPGG' in raw
        assert 'UNTRUSTED' not in raw
        assert 'Englisch' in raw and 'Paraphrase' in raw
        assert 'Leichter Sprache' in raw and '12 Wörter' in raw
    asyncio.run(run())


def test_unknown_or_forged_evidence_never_calls_explanation_model():
    from backend.streaming import stream_explanation
    async def run():
        class Forbidden:
            async def stream_complete(self, *args, **kwargs):
                raise AssertionError('No model call without verified evidence')
                yield ''
        answer = AnswerResponse(status='nicht_belegt', antwort='Weiß ich nicht.', quellen=[], aussagen=[])
        assert [s async for s in stream_explanation(Forbidden(), 'Frage?', answer, meter=UsageMeter())] == []
        forged = AnswerResponse(status='belegt', antwort='x', quellen=[], aussagen=[AnswerClaim(
            text='Unbelegt', quellen_id='Q999', beleg='Frei erfundener Beleg.')])
        assert [s async for s in stream_explanation(Forbidden(), 'Frage?', forged, meter=UsageMeter())] == []
    asyncio.run(run())


def test_explanation_consumer_close_propagates_to_azure_generator():
    from backend.streaming import stream_explanation
    async def run():
        quote = 'Der Pflegebedarf dauert mindestens sechs Monate.'
        answer = AnswerResponse(status='belegt', antwort='x', quellen=[AnswerSource(
            id='Q1', title='Pflegegeld', excerpt=quote, citation='§ 4 BPGG', read={})],
            aussagen=[AnswerClaim(text=quote, quellen_id='Q1', beleg=quote)])
        class Spy:
            settings, closed = AzureSettings(), False
            async def stream_complete(self, body, usage_meter=None):
                try:
                    yield 'provisional'
                    await asyncio.Event().wait()
                finally:
                    self.closed = True
        spy = Spy()
        async with aclosing(stream_explanation(spy, 'Pflegegeld?', answer, meter=UsageMeter())) as stream:
            assert await anext(stream) == 'provisional'
        assert spy.closed
    asyncio.run(run())
