"""LangChain model interface over the bounded Azure transport.

The transport remains responsible for Azure envelopes, strict SSE completion,
usage and cancellation. Framework metadata is internal and never a user answer.
"""
from contextlib import aclosing
from copy import deepcopy
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage, ToolMessage, convert_to_openai_messages
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langsmith import tracing_context
from pydantic import Field


def wire_messages(messages):
    """Keep raw tool arguments lossless, including previously rejected JSON.

    Such messages are still untrusted protocol data. Parsing/authorization is
    performed by the tool boundary, not by a convenience message converter.
    """
    result=[]
    types={'system':SystemMessage,'user':HumanMessage,'assistant':AIMessage}
    for message in messages:
        data=deepcopy(message)
        content=data.get('content') or ''
        kwargs={'content':content,'additional_kwargs':{'sv_wire':data}}
        if data.get('role')=='tool':
            result.append(ToolMessage(tool_call_id=data['tool_call_id'],**kwargs))
        else:
            result.append(types[data['role']](**kwargs))
    return result


def openai_messages(messages):
    result=[]
    for message in messages:
        if 'sv_wire' in message.additional_kwargs:
            result.append(deepcopy(message.additional_kwargs['sv_wire']))
        else:
            result.extend(convert_to_openai_messages([message]))
    return result


class AzureChatModel(BaseChatModel):
    """Async-only, non-caching model; application transport enforces budgets."""
    bridge:Any=Field(exclude=True,repr=False)
    meter:Any=Field(default=None,exclude=True,repr=False)

    @property
    def _llm_type(self):
        return 'sv-azure-bounded'

    def _generate(self,*args,**kwargs):
        raise NotImplementedError('Use the asynchronous model interface.')

    async def agenerate(self,messages,stop=None,callbacks=None,**kwargs):
        # Enforce privacy even if LANGSMITH_TRACING/LANGCHAIN_TRACING_V2 is true.
        with tracing_context(enabled=False):
            return await super().agenerate(messages,stop=stop,callbacks=[],**kwargs)

    async def astream(self,input,config=None,*,stop=None,**kwargs):
        with tracing_context(enabled=False):
            async with aclosing(super().astream(input,{**(config or {}),'callbacks':[]},stop=stop,**kwargs)) as chunks:
                async for chunk in chunks:
                    yield chunk

    async def _agenerate(self,messages,stop=None,run_manager=None,**kwargs):
        body={**kwargs.get('wire_parameters',{}),'messages':openai_messages(messages)}
        choice=await self.bridge._complete_http(body,self.meter)
        content=choice['message'].get('content')
        message=AIMessage(content=content if isinstance(content,str) else '')
        return ChatResult(generations=[ChatGeneration(message=message,
            generation_info={'sv_choice':choice})])

    async def _astream(self,messages,stop=None,run_manager=None,**kwargs):
        body={**kwargs.get('wire_parameters',{}),'messages':openai_messages(messages)}
        async with aclosing(self.bridge._stream_http(body,self.meter)) as deltas:
            async for text in deltas:
                yield ChatGenerationChunk(message=AIMessageChunk(content=text))
