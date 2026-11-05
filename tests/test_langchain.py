"""Framework integration preserves the transport and completed-memory boundaries."""
import asyncio
import json

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, AIMessage

from backend.assistant import AzureAssistant, AzureSettings


def assistant(transport):
    return AzureAssistant(transport=transport,settings=AzureSettings(AZURE_API_KEY='synthetic-test-key',
        openai_base_url='https://unit.openai.azure.com/openai/v1'))


def test_completions_use_actual_langchain_chat_model_and_preserve_raw_tool_protocol():
    seen=[]
    choice={'message':{'content':None,'tool_calls':[{'id':'call1','type':'function','function':{
        'name':'search_knowledge','arguments':'{"query":"Reha"}'}}]},'finish_reason':'tool_calls'}
    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200,json={'choices':[choice]})
    bot=assistant(httpx.MockTransport(handle))
    factory=getattr(bot,'chat_model',None)
    assert callable(factory)
    assert isinstance(factory(),BaseChatModel)
    body={'model':'gpt-5-4-mini','messages':[{'role':'user','content':'Reha'}],'store':False}
    assert asyncio.run(bot.complete(body))==choice
    assert seen==[body]


def test_langchain_does_not_reparse_previously_rejected_tool_arguments():
    def handle(request):
        body=json.loads(request.content)
        assert body['messages'][1]['tool_calls'][0]['function']['arguments']=='{broken-json'
        return httpx.Response(200,json={'choices':[{'message':{'content':'done'},'finish_reason':'stop'}]})
    bot=assistant(httpx.MockTransport(handle))
    result=asyncio.run(bot.complete({'model':'gpt-5-4-mini','messages':[
        {'role':'user','content':'Reha'},
        {'role':'assistant','content':None,'tool_calls':[{'id':'call1','type':'function',
            'function':{'name':'search_knowledge','arguments':'{broken-json'}}]},
        {'role':'tool','tool_call_id':'call1','content':'{"error":"invalid_arguments"}'}]}))
    assert result['finish_reason']=='stop'


def test_history_uses_typed_messages_only_completed_original_answers():
    import backend
    from pathlib import Path
    module=Path(backend.__file__).with_name('conversation.py')
    assert module.is_file()
    from backend.conversation import history_messages
    turns=[{'frage':f'Question{i}', 'antwort':{'antwort':f'Original{i}',
        'erklaerung':{'text':'Do not treat paraphrase as memory evidence'}}} for i in range(30)]
    messages=history_messages(turns)
    assert len(messages)==12
    assert isinstance(messages[0],HumanMessage) and isinstance(messages[1],AIMessage)
    assert messages[0].content=='Question24' and messages[-1].content=='Original29'
    assert 'paraphrase' not in str(messages)
    assert history_messages([])==[]


def test_history_never_exceeds_character_budget_or_splits_question_answer_pairs():
    from pathlib import Path
    import backend
    assert Path(backend.__file__).with_name('conversation.py').is_file()
    from backend.conversation import history_messages
    turns=[{'frage':'F'*500,'antwort':{'antwort':'Q'*700}} for _ in range(20)]
    messages=history_messages(turns)
    assert len(messages)%2==0
    assert sum(len(m.content) for m in messages)<=6000
    assert messages[0].type=='human' and messages[-1].type=='ai'


def test_model_tracing_stays_off_even_if_environment_enables_it(monkeypatch):
    from langsmith import get_tracing_context
    monkeypatch.setenv('LANGSMITH_TRACING','true')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2','true')
    contexts=[]
    def handle(request):
        contexts.append(get_tracing_context().get('enabled'))
        return httpx.Response(200,json={'choices':[{'message':{'content':'done'},'finish_reason':'stop'}]})
    bot=assistant(httpx.MockTransport(handle))
    assert callable(getattr(bot,'chat_model',None))
    assert asyncio.run(bot.complete({'messages':[{'role':'user','content':'Synthetic'}]}))['message']['content']=='done'
    assert contexts==[False]


def test_global_langchain_cache_never_retains_chat_inputs():
    from langchain_core.caches import InMemoryCache
    from langchain_core.globals import get_llm_cache,set_llm_cache
    previous=get_llm_cache();cache=InMemoryCache();calls=[]
    def handle(request):
        calls.append(request)
        return httpx.Response(200,json={'choices':[{'message':{'content':'done'},'finish_reason':'stop'}]})
    bot=assistant(httpx.MockTransport(handle))
    async def run():
        body={'messages':[{'role':'user','content':'Only a synthetic demo'}]}
        await bot.complete(body)
        await bot.complete(body)
    try:
        set_llm_cache(cache)
        asyncio.run(run())
        assert len(calls)==2
        assert not cache._cache
    finally:
        set_llm_cache(previous)


def test_stream_stays_plain_text_when_environment_requests_content_blocks(monkeypatch):
    from tests.test_streaming import Wire,event,DONE,assistant as stream_assistant
    monkeypatch.setenv('LC_OUTPUT_VERSION','v1')
    wire=Wire([event({'content':'Plain '}),event({'content':'text'}),event(finish='stop'),DONE])
    bot=stream_assistant(wire)
    async def run():
        return [chunk async for chunk in bot.stream_complete({'messages':[]})]
    assert asyncio.run(run())==['Plain ','text']
