"""Framework orchestration must preserve public-only, raw-contract boundaries."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from langchain_core.tools import StructuredTool
from langgraph.graph.state import CompiledStateGraph
from langsmith import get_tracing_context, tracing_context

from backend.agent import PublicAgent
from backend.contracts import ContractRegistry
from backend.telemetry import Telemetry
from backend.tool_service import ToolService
from backend.usage import UsageMeter
from tests.fixtures import FixtureExecutor


def choice(*calls):
    return {'message': {'tool_calls': list(calls), 'content': 'Planner prose is never final evidence.'},
            'finish_reason': 'tool_calls' if calls else 'stop'}


def call(name, arguments, index=1):
    return {'id': f'call_{index}', 'type': 'function',
            'function': {'name': name, 'arguments': json.dumps(arguments)}}


class Planner:
    settings = SimpleNamespace(openai_model='synthetic-model')

    def __init__(self, choices):
        self.choices = iter(choices)
        self.requests = []

    async def complete(self, body, meter):
        assert get_tracing_context()['enabled'] is False
        self.requests.append(body)
        return next(self.choices)


def service(tmp_path, executor=None):
    registry = ContractRegistry()
    return ToolService(registry, executor or FixtureExecutor(),
                       Telemetry(tmp_path / 'telemetry.sqlite', registry.tools))


def test_agent_is_a_real_graph_with_no_persistent_checkpoint_or_cache(tmp_path):
    agent = PublicAgent(Planner([]), service(tmp_path))
    assert isinstance(agent.graph, CompiledStateGraph)
    assert {'plan', 'tools', 'fallback', 'finish'} <= set(agent.graph.get_graph().nodes)
    assert not agent.graph.checkpointer
    assert agent.graph.cache is None
    assert agent.graph.store is None
    tools = agent.structured_tools()
    assert len(tools) == 9 and all(isinstance(tool, StructuredTool) for tool in tools.values())
    assert 'prefill_form' not in tools and 'get_profile' not in tools


def test_graph_routes_plan_tool_plan_reader_then_finish_via_structured_tools(tmp_path, monkeypatch):
    executor = FixtureExecutor()
    planner = Planner([
        choice(call('search_knowledge', {'query': 'Rehabilitation'}, 1)),
        choice(call('read_source_page', {'source_id': 'oegk_serviceratgeber_2026', 'page': 1}, 2)),
        choice(),
    ])
    agent = PublicAgent(planner, service(tmp_path, executor))
    invoked = []
    original = StructuredTool.ainvoke
    async def observed(tool, value, *args, **kwargs):
        assert get_tracing_context()['enabled'] is False
        invoked.append((tool.name, value))
        return await original(tool, value, *args, **kwargs)
    monkeypatch.setattr(StructuredTool, 'ainvoke', observed)
    result = asyncio.run(agent.gather('Rehabilitation', UsageMeter()))
    assert [name for name, _ in invoked] == ['search_knowledge', 'read_source_page']
    assert [step.tool_name for step in result.steps] == ['search_knowledge', 'read_source_page']
    assert len(planner.requests) == 3 and result.hits
    assert result.reason is None


def test_structured_tools_preserve_raw_invalid_types_for_normative_validation(tmp_path):
    executor = FixtureExecutor()
    agent = PublicAgent(Planner([]), service(tmp_path, executor))
    tool = agent.structured_tools()['search_knowledge']
    async def run():
        with tracing_context(enabled=False):
            for raw in [{'query': 'Reha', 'limit': True}, {'query': 'Reha', 'limit': '3'},
                        {'query': 'Reha', 'unknown': 'never-echo'}, [], None, 42]:
                outcome = await tool.ainvoke({'arguments': raw}, config={'callbacks': []})
                assert outcome.status == 400 and outcome.payload['error']['code'] == 'invalid_arguments'
                assert 'never-echo' not in json.dumps(outcome.payload)
    asyncio.run(run())
    assert executor.calls == []


def test_graph_and_fallback_disable_external_tracing_even_when_environment_enables_it(tmp_path, monkeypatch):
    monkeypatch.setenv('LANGSMITH_TRACING', 'true')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'true')
    observations = []
    class ObservedExecutor(FixtureExecutor):
        def __call__(self, *args, **kwargs):
            observations.append(get_tracing_context()['enabled'])
            return super().__call__(*args, **kwargs)
    planner = Planner([choice()])
    agent = PublicAgent(planner, service(tmp_path, ObservedExecutor()))
    original = CompiledStateGraph.ainvoke
    async def observed(graph, *args, **kwargs):
        observations.append(get_tracing_context()['enabled'])
        return await original(graph, *args, **kwargs)
    monkeypatch.setattr(CompiledStateGraph, 'ainvoke', observed)
    result = asyncio.run(agent.gather('Rehabilitation', UsageMeter()))
    assert result.mode == 'rueckfall' and result.hits
    assert observations and all(value is False for value in observations)
    assert get_tracing_context()['enabled'] is None


def test_graph_state_does_not_leak_passages_between_invocations(tmp_path):
    executor = FixtureExecutor()
    planner = Planner([choice(), choice()])
    agent = PublicAgent(planner, service(tmp_path, executor))
    async def run():
        first = await agent.gather('Rehabilitation', UsageMeter())
        second = await agent.gather('Quantenphysik', UsageMeter())
        return first, second
    first, second = asyncio.run(run())
    assert first.hits and second.hits == []
    assert len(first.steps) == len(second.steps) == 1
    assert len(planner.requests[1]['messages']) == 2


def test_graph_round_limit_stops_after_max_rounds_then_falls_back(tmp_path):
    executor = FixtureExecutor()
    rounds = PublicAgent.MAX_ROUNDS
    planner = Planner([choice(call('search_knowledge', {'query': 'Quantenphysik'}, i)) for i in range(rounds)])
    agent = PublicAgent(planner, service(tmp_path, executor))
    result = asyncio.run(agent.gather('Quantenphysik', UsageMeter()))
    assert len(planner.requests) == rounds
    assert result.reason == 'round_limit' and result.mode == 'rueckfall'
    # one tool call per round plus the fallback search
    assert len(executor.calls) == len(result.steps) == rounds + 1


def test_direct_structured_tool_invocation_disables_inherited_tracing(tmp_path, monkeypatch):
    monkeypatch.setenv('LANGSMITH_TRACING', 'true')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'true')
    tool = PublicAgent(Planner([]), service(tmp_path)).structured_tools()['search_knowledge']
    original = StructuredTool.arun
    async def observed(tool, *args, **kwargs):
        assert get_tracing_context()['enabled'] is False
        return await original(tool, *args, **kwargs)
    monkeypatch.setattr(StructuredTool, 'arun', observed)
    async def run():
        with tracing_context(enabled=True):
            result = await tool.ainvoke({'arguments': {'query': 'Rehabilitation'}})
            assert get_tracing_context()['enabled'] is True
            return result
    assert asyncio.run(run()).status == 200
