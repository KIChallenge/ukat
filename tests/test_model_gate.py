"""Shared model-call gate: configurable concurrency, oldest turn first, deadline-aware waiting."""
import asyncio
import json
import time
from contextlib import AsyncExitStack

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.assistant import AzureAssistant, AzureSettings
from backend.main import create_app
from backend.model_gate import BUSY, LIMIT, ModelGate, model_turn, within_turn
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, start


def slow_assistant(delay, *, concurrency=4, per_minute=60, seen=None):
    """Azure stand-in whose every call takes `delay` seconds; records parallel calls."""
    running = {'now': 0, 'max': 0}
    class Slow(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            running['now'] += 1
            running['max'] = max(running['max'], running['now'])
            try:
                await asyncio.sleep(delay)
            finally:
                running['now'] -= 1
            return httpx.Response(200, json={'choices': [{'message': {'content': '{}'}, 'finish_reason': 'stop'}]})
    settings = AzureSettings(AZURE_API_KEY='gate-test-secret', openai_base_url='https://unit.openai.azure.com/openai/v1',
                             max_requests_per_minute=per_minute, max_concurrent_requests=concurrency)
    return AzureAssistant(settings=settings, transport=Slow()), running


async def turn(assistant, calls, budget=50.0):
    """One chat turn: sequential model calls, like planner → agent → quotes → explanation."""
    loop = asyncio.get_running_loop()
    async with model_turn(budget):
        for _ in range(calls):
            await assistant._complete_http({'messages': []})
    return loop.time()


def test_concurrency_is_configurable_with_a_safe_default(monkeypatch):
    configure(monkeypatch)
    assert AzureSettings().max_concurrent_requests == 4
    monkeypatch.setenv('AZURE_MAX_CONCURRENT_REQUESTS', '3')
    assert AzureAssistant().gate.concurrency == 3
    async def run():
        assistant, running = slow_assistant(.1, concurrency=3)
        await asyncio.gather(*(turn(assistant, 2) for _ in range(5)))
        assert running['max'] == 3 and assistant.gate.active == 0
    asyncio.run(run())


def test_parallel_turns_no_longer_queue_behind_two_slots():
    """Measured before the fix: 3 turns × 9 calls, Semaphore(2) → 1.5 × a single turn."""
    async def run():
        assistant, _ = slow_assistant(.05)
        loop = asyncio.get_running_loop()
        started = loop.time()
        ends = await asyncio.gather(*(turn(assistant, 9) for _ in range(3)))
        # A single turn takes 9 × 0.05 = 0.45 s; three turns run side by side.
        assert max(ends)-started < .7
    asyncio.run(run())


def test_running_turn_is_served_before_newer_turns():
    async def run():
        assistant, _ = slow_assistant(.05, concurrency=1)
        loop = asyncio.get_running_loop()
        started = loop.time()
        async def later(index):
            await asyncio.sleep(.01*index)  # turns start one after another
            return index, await turn(assistant, 4)
        ends = dict(await asyncio.gather(*(later(i) for i in range(4))))
        # Finish order follows the start order. The oldest turn waits at most for the
        # call that is running when it asks (8 call durations), not for the whole
        # queue (4 turns × 4 calls = 16 durations with first-come, first-served calls).
        assert sorted(ends, key=ends.get) == [0, 1, 2, 3]
        assert ends[0]-started < 9*.05
    asyncio.run(run())


def test_waiting_respects_the_turn_deadline_and_fails_fast_with_clear_message():
    async def run():
        gate = ModelGate(concurrency=1, per_minute=60, wait_seconds=30)
        loop = asyncio.get_running_loop()
        async with gate.slot():  # someone else holds the only slot
            async with model_turn(2) as current:
                with pytest.raises(HTTPException) as exc:
                    async with gate.slot():
                        pass
                # Gave up a margin before the deadline, not with a 504 at the end.
                assert loop.time() < current.deadline
            assert exc.value.status_code == 429 and exc.value.detail == BUSY
            assert int(exc.value.headers['Retry-After']) >= 1
            assert gate.active == 1
        assert gate.active == 0 and not any(not w[2].done() for w in gate.waiters)
        # With less than MIN_CALL_SECONDS left, a turn does not start another call.
        async with model_turn(10) as late:
            late.started, late.deadline = loop.time()-9, loop.time()+1
            with pytest.raises(HTTPException):
                async with gate.slot():
                    pass
        assert gate.calls and len(gate.calls) == 1  # only the holder's call
    asyncio.run(run())


def test_cancelled_waiter_hands_the_slot_on():
    async def run():
        gate = ModelGate(concurrency=1, per_minute=60, wait_seconds=30)
        held = AsyncExitStack()
        await held.enter_async_context(gate.slot())
        async def use():
            async with gate.slot():
                return 'ok'
        cancelled, waiting = asyncio.create_task(use()), asyncio.create_task(use())
        await asyncio.sleep(0)
        cancelled.cancel()
        await held.aclose()
        assert await waiting == 'ok'
        assert cancelled.cancelled() and gate.active == 0
    asyncio.run(run())


def test_minute_cap_waits_within_the_deadline_or_fails_at_once(monkeypatch):
    async def run():
        gate = ModelGate(concurrency=4, per_minute=2, wait_seconds=30)
        async with model_turn(50):
            for _ in range(2):
                async with gate.slot():
                    pass
            # The next free minute slot comes after this turn's deadline: no waiting.
            started = time.monotonic()
            with pytest.raises(HTTPException) as exc:
                async with gate.slot():
                    pass
            assert time.monotonic()-started < .1
            assert exc.value.status_code == 429 and exc.value.detail == LIMIT
            assert 55 <= int(exc.value.headers['Retry-After']) <= 60
        # A slot that frees up before the deadline is waited for.
        monkeypatch.setattr(ModelGate, 'WINDOW', .2)
        gate = ModelGate(concurrency=4, per_minute=2, wait_seconds=30)
        async with model_turn(50):
            for _ in range(3):
                async with gate.slot():
                    pass
        assert len(gate.calls) <= 2
    asyncio.run(run())


def test_minute_cap_lets_running_turns_finish_instead_of_failing_them_all():
    """Measured before the fix: 3 parallel turns at 10 calls/minute all failed with 429."""
    async def run():
        assistant, _ = slow_assistant(.02, per_minute=10)
        async def attempt(index):
            await asyncio.sleep(.01*index)
            try:
                await turn(assistant, 8)
                return 'ok'
            except HTTPException as exc:
                return exc.status_code, exc.detail
        results = await asyncio.gather(*(attempt(i) for i in range(3)))
        assert results == ['ok', (429, LIMIT), (429, LIMIT)]
    asyncio.run(run())


def test_concurrent_demo_turns_end_ok_or_with_clear_429_never_504(monkeypatch, tmp_path):
    from backend.models import QuestionRequest
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    monkeypatch.setenv('AZURE_MAX_REQUESTS_PER_MINUTE', '10')
    monkeypatch.setenv('SV_AGENT_TIMEOUT_SECONDS', '5')
    async def handle(request):
        await asyncio.sleep(.1)
        body = json.loads(request.content)
        if body.get('stream'):
            chunks = [{'choices': [{'index': 0, 'delta': {'content': 'Zuständig ist die ÖGK.'}, 'finish_reason': None}]},
                      {'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]}]
            return httpx.Response(200, text=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n',
                                  headers={'Content-Type': 'text/event-stream'})
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'Ignored', 'quellen_id': 'Q1',
            'beleg': 'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        demo = client.app.state.demo
        principals = []
        for _ in range(3):
            client.cookies.clear()
            start(client)
            principals.append(demo.store.resolve(client.cookies.get('sv_demo')))
        class Request:
            async def is_disconnected(self):
                return False
        async def chat(index, principal):
            await asyncio.sleep(.02*index)
            stream = within_turn(demo.events(Request(), QuestionRequest(frage='Rehabilitation'), principal),
                                 demo.settings.agent_timeout_seconds)
            text = ''.join([chunk async for chunk in stream])
            return parse_events(text), time.monotonic()
        async def run():
            return await asyncio.gather(*(chat(i, p) for i, p in enumerate(principals)))
        started = time.monotonic()
        results = asyncio.run(run())
        finished_first = results[0][1]
        assert results[0][0][-1]['data'] == {'ok': True}
        for events, ended in results[1:]:
            error = next(e['data'] for e in events if e['event'] == 'error')
            # 10 calls/minute cover one turn (8 reserved): the others get the limit at once.
            assert error['code'] == 429 and error['message'] == LIMIT
            assert ended < finished_first
        assert finished_first-started < 5
