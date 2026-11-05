"""Private drafts use verified server identity, never a client-chosen session."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.runtime import LibraryRuntime
from sv_knowledge.private_store import PrivateStore


def test_private_library_call_receives_verified_account():
    calls=[]
    def invoke(name,arguments,session=None):
        calls.append((name,arguments,session))
        return {'ok':True}
    service=SimpleNamespace(contract=SimpleNamespace(tools={'prefill_form':{'privacy':'private'}}),
        private_handlers={'prefill_form':object()},tool_names=lambda:['prefill_form'],call=invoke)
    runtime=LibraryRuntime(service)
    assert runtime('prefill_form',{'form_id':'pva_pflegegeld'},account_id='verified-account')=={'ok':True}
    assert calls==[('prefill_form',{'form_id':'pva_pflegegeld'},'verified-account')]


def test_pdf_download_is_authenticated_scoped_and_never_logged(tmp_path,monkeypatch):
    store=PrivateStore(tmp_path/'private.sqlite')
    stored=store.save_draft('owner-account','pva_pflegegeld',{},'synthetic.pdf',b'%PDF-synthetic-only')
    service=SimpleNamespace(private=store,tool_names=lambda:[],index_build_id=None)
    runtime=LibraryRuntime(service)
    monkeypatch.setenv('SV_PRIVATE_TOOL_TOKEN','private-test-token')
    monkeypatch.setenv('SV_PRIVATE_ACCOUNT_ID','owner-account')
    log=tmp_path/'queries.sqlite'
    try:
        with TestClient(create_app(runtime,telemetry_path=log)) as client:
            path='/api/v1/drafts/'+stored['file_ref']+'/pdf'
            assert client.get(path).status_code==401
            assert client.get(path,headers={'X-Session-Id':'owner-account'}).status_code==401
            response=client.get(path,headers={'Authorization':'Bearer private-test-token'})
            assert response.status_code==200
            assert response.content==b'%PDF-synthetic-only'
            assert response.headers['content-type']=='application/pdf'
            assert response.headers['cache-control']=='no-store'
            assert response.headers['content-disposition']=='attachment; filename="form-draft.pdf"'
            assert client.get('/api/v1/statistik').json()['gesamt']==0
        monkeypatch.setenv('SV_PRIVATE_ACCOUNT_ID','other-account')
        with TestClient(create_app(runtime,telemetry_path=log)) as other:
            response=other.get(path,headers={'Authorization':'Bearer private-test-token'})
            assert response.status_code==404
            assert 'owner-account' not in response.text
    finally:
        store.conn.close()


def test_session_deletion_waits_for_inflight_private_tool(tmp_path):
    import threading
    store=PrivateStore(tmp_path/'private.sqlite')
    lock=threading.Lock()
    runtime=LibraryRuntime(SimpleNamespace(private=store,lock=lock))
    started,finished=threading.Event(),threading.Event()
    result=[]
    def delete():
        started.set()
        result.append(runtime.delete_session('owner-account'))
        finished.set()
    try:
        with lock:
            worker=threading.Thread(target=delete);worker.start()
            assert started.wait(1)
            assert not finished.wait(0.05)
            saved=store.save_draft('owner-account','pva_pflegegeld',{},'synthetic.pdf',b'%PDF-synthetic')
        worker.join(2)
        assert finished.is_set() and result==[{'deleted':1}]
        assert store.get_pdf('owner-account',saved['file_ref']) is None
    finally:
        store.conn.close()
