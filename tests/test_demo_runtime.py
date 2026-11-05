"""No session query reaches the embedding provider, even on failure."""
import threading
from types import SimpleNamespace

import pytest

from backend import runtime


def test_demo_search_temporarily_disables_embedder_under_knowledge_lock():
    embedding=object()
    seen=[]
    def search(svc,args):
        assert svc.lock.locked()
        seen.append(svc.embedder)
        return {'found':args['query']}
    service=SimpleNamespace(lock=threading.Lock(),embedder=embedding,
        contract=SimpleNamespace(validate_request=lambda name,args:args),
        handlers={'search_knowledge':search},private_handlers={})
    executor=runtime.LibraryRuntime(service)
    demo_class=getattr(runtime,'DemoExecutor',None)
    assert demo_class is not None
    assert demo_class(executor)('search_knowledge',{'query':'Fictional demo'})=={'found':'Fictional demo'}
    assert seen==[None]
    assert service.embedder is embedding


def test_demo_search_restores_embedder_after_failure():
    embedding=object()
    def broken(svc,args):
        assert svc.embedder is None
        raise ValueError('sanitized by dispatcher')
    service=SimpleNamespace(lock=threading.Lock(),embedder=embedding,
        contract=SimpleNamespace(validate_request=lambda name,args:args),
        handlers={'search_knowledge':broken},private_handlers={})
    demo_class=getattr(runtime,'DemoExecutor',None)
    assert demo_class is not None
    with pytest.raises(ValueError):
        demo_class(runtime.LibraryRuntime(service))('search_knowledge',{})
    assert service.embedder is embedding


def test_revoked_demo_cannot_write_private_records_even_if_previously_authorized():
    writes=[]
    service=SimpleNamespace(lock=threading.Lock(),
        contract=SimpleNamespace(validate_request=lambda name,args:args),
        handlers={},private_handlers={'prefill_form':lambda *args:writes.append(args)})
    demo_class=getattr(runtime,'DemoExecutor',None)
    assert demo_class is not None
    with pytest.raises(runtime.ToolUnavailable):
        demo_class(runtime.LibraryRuntime(service),active=lambda _:False)(
            'prefill_form',{},account_id='revoked-demo')
    assert writes==[]


@pytest.mark.parametrize('name',['get_form','prefill_form'])
def test_demo_dispatch_preserves_library_tool_errors(name):
    from sv_knowledge.tools.core import ToolError
    def missing(*args):
        raise ToolError('not_found','Missing synthetic record')
    private=name=='prefill_form'
    service=SimpleNamespace(lock=threading.Lock(),
        contract=SimpleNamespace(validate_request=lambda name,args:args),
        handlers={} if private else {name:missing},private_handlers={name:missing} if private else {})
    result=runtime.DemoExecutor(runtime.LibraryRuntime(service))(name,{},account_id='demo-owner')
    assert result['error']['code']=='not_found'
