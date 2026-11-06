"""No-login demo is explicit, browser scoped, and isolated from MCP auth."""
import json

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure, response

ORIGIN={'Origin':'https://testserver'}


def enable(monkeypatch,tmp_path):
    monkeypatch.setenv('SV_DEMO_ENABLED','true')
    monkeypatch.setenv('SV_DEMO_DB',str(tmp_path/'demo.sqlite'))
    monkeypatch.setenv('SV_CORS_ORIGINS','["https://testserver"]')


def start(client):
    r=client.post('/api/v1/demo/session',headers=ORIGIN,json={'synthetic_only':True})
    assert r.status_code==200, r.text
    return {**ORIGIN,'X-CSRF-Token':r.json()['csrf_token']}


def test_demo_default_disabled_and_requires_explicit_acknowledgement(monkeypatch,tmp_path):
    with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as client:
        assert client.post('/api/v1/demo/session',headers=ORIGIN,json={'synthetic_only':True}).status_code==404
    enable(monkeypatch,tmp_path)
    with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as client:
        for body in ({},{'synthetic_only':False},{'synthetic_only':'true'},{'synthetic_only':True,'password':'never-echo'}):
            r=client.post('/api/v1/demo/session',headers=ORIGIN,json=body)
            assert r.status_code==400
            assert 'never-echo' not in r.text
        assert client.post('/api/v1/demo/session',json={'synthetic_only':True}).status_code==403
        r=client.post('/api/v1/demo/session',headers=ORIGIN,json={'synthetic_only':True})
        assert r.status_code==200
        assert r.json()['demo'] is True
        assert 'HttpOnly' in r.headers['set-cookie'] and 'Secure' in r.headers['set-cookie']
        assert 'SameSite=strict' in r.headers['set-cookie']
        assert r.headers['cache-control']=='no-store'


def test_demo_cookie_scopes_private_rest_but_not_mcp_and_requires_csrf(monkeypatch,tmp_path):
    from tests.test_tools import call
    enable(monkeypatch,tmp_path)
    executor=FixtureExecutor()
    with TestClient(create_app(executor),base_url='https://testserver') as client:
        headers=start(client)
        assert client.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'}).status_code==403
        assert client.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'},headers={**headers,'Origin':'https://evil.invalid'}).status_code==403
        result=client.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'},headers=headers)
        assert result.status_code==200, result.text
        principal=executor.calls[-1][2]
        assert principal.startswith('demo_')
        result=call(client,'prefill_form',{'form_id':'pva_pflegegeld'})
        assert result['isError'] is True
        assert client.get('/api/v1/chat/history').json()['turns']==[]
        with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as other:
            other_headers=start(other)
            assert other_headers!=headers
            assert other.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'},headers=other_headers).status_code==200
            assert other.app.state.tool_service.executor.calls[-1][2]!=principal


def test_stream_genuine_deltas_verified_sources_and_followup_memory(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path);configure(monkeypatch)
    calls=[]
    def handle(request):
        body=json.loads(request.content);calls.append(body)
        if body.get('stream'):
            chunks=[{'choices':[{'index':0,'delta':{'content':text},'finish_reason':None}]} for text in ['Zuständig ','ist die ÖGK.']]
            chunks+=[{'choices':[{'index':0,'delta':{},'finish_reason':'stop'}]},
                {'choices':[],'usage':{'prompt_tokens':10,'completion_tokens':5,'total_tokens':15}}]
            return httpx.Response(200,text=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n',headers={'Content-Type':'text/event-stream'})
        if body.get('response_format',{}).get('json_schema',{}).get('name')=='lotse_plan':
            return response(plan(suchfrage='Wer ist für Rehabilitation zuständig?',
                folgefragen=['Welche Unterlagen brauche ich?','Wo stelle ich den Antrag?']))
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Ignored paraphrase','quellen_id':'Q1',
            'beleg':'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(FixtureExecutor(),azure_transport=httpx.MockTransport(handle)),base_url='https://testserver') as client:
        headers=start(client)
        r=client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Rehabilitation'})
        assert r.status_code==200 and r.headers['content-type'].startswith('text/event-stream')
        events=parse_events(r.text)
        assert [e['data']['text'] for e in events if e['event']=='explanation_delta']==['Zuständig ','ist die ÖGK.']
        assert next(e['data'] for e in events if e['event']=='sources')['aussagen'][0]['text']=='Zuständiger Sozialversicherungsträger: ÖGK.'
        answer=next(e['data'] for e in events if e['event']=='result')
        assert answer['erklaerung']['text']=='Zuständig ist die ÖGK.'
        assert answer['usage']['model_calls']==3  # planner, verified answer, explanation
        assert answer['vorschlaege']==['Welche Unterlagen brauche ich?','Wo stelle ich den Antrag?']
        assert answer['rueckfrage'] is None
        assert events[-1]['event']=='done'
        history=client.get('/api/v1/chat/history').json()['turns']
        assert len(history)==1 and history[0]['frage']=='Rehabilitation'
        assert client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Und wer ist zuständig?'}).status_code==200
        assert len(client.get('/api/v1/chat/history').json()['turns'])==2
        plans=[b for b in calls if b.get('response_format',{}).get('json_schema',{}).get('name')=='lotse_plan']
        assert len(plans)==2 and 'Rehabilitation' in plans[1]['messages'][1]['content']  # history reaches the planner


def plan(aktion='suche',suchfrage='',rueckfrage='',warum='',optionen=(),folgefragen=()):
    return {'aktion':aktion,'suchfrage':suchfrage,'rueckfrage':rueckfrage,'warum':warum,
            'optionen':list(optionen),'folgefragen':list(folgefragen)}


def test_clarification_with_quick_replies_is_saved_and_limited_to_two_in_a_row(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path);configure(monkeypatch)
    planner_inputs=[]
    def handle(request):
        body=json.loads(request.content)
        if body.get('stream'):
            chunks=[{'choices':[{'index':0,'delta':{'content':'Antwort.'},'finish_reason':'stop'}]},
                    {'choices':[],'usage':{'total_tokens':5}}]
            return httpx.Response(200,text=''.join('data: '+json.dumps(c)+'\n\n' for c in chunks)+'data: [DONE]\n\n',
                headers={'Content-Type':'text/event-stream'})
        if body['response_format']['json_schema']['name']=='lotse_plan':
            planner_inputs.append(json.loads(body['messages'][1]['content']))
            # The model keeps asking (never the identical question twice in a row, see test_rueckfragen);
            # the server must stop after two clarifications in a row.
            if len(planner_inputs)==2:
                return response(plan('rueckfrage',suchfrage='Pflegegeld für die Mutter beantragen',
                    rueckfrage='In welchem Bundesland wohnt Ihre Mutter?',warum='Davon hängt die zuständige Stelle ab.',
                    optionen=['Wien','Tirol']))
            return response(plan('rueckfrage',suchfrage='Pflegegeld für die Mutter beantragen',
                rueckfrage='Von welcher Stelle bekommt Ihre Mutter ihre Pension?',
                warum='Davon hängt die zuständige Stelle ab.',
                optionen=['Pensionsversicherung (PVA)','Selbständige (SVS)','Weiß ich nicht']))
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'x','quellen_id':'Q1',
            'beleg':'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(FixtureExecutor(),azure_transport=httpx.MockTransport(handle)),base_url='https://testserver') as client:
        headers=start(client)
        for turn,text in enumerate(['Meine Mutter braucht Hilfe im Alltag','Pensionsversicherung (PVA)']):
            events=parse_events(client.post('/api/v1/chat/stream',headers=headers,json={'frage':text}).text)
            asked=next(e['data'] for e in events if e['event']=='rueckfrage')
            if turn==1:
                assert asked['frage']=='In welchem Bundesland wohnt Ihre Mutter?'
            else:
                assert asked=={'frage':'Von welcher Stelle bekommt Ihre Mutter ihre Pension?',
                    'warum':'Davon hängt die zuständige Stelle ab.',
                    'optionen':['Pensionsversicherung (PVA)','Selbständige (SVS)','Öffentlicher Dienst (BVAEB)',
                        'Anderer Träger','Das weiß ich nicht']}
            result=next(e['data'] for e in events if e['event']=='result')
            assert result['status']=='rueckfrage' and result['quellen']==[] and result['vorschlaege']==[]
            assert result['usage']['model_calls']==1
            assert not any(e['event'] in ('sources','explanation_delta') for e in events)
            assert events[-1]=={'event':'done','data':{'ok':True}}
        third=parse_events(client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Wien'}).text)
        assert not any(e['event']=='rueckfrage' for e in third)
        assert next(e['data'] for e in third if e['event']=='result')['status']=='belegt'
        assert [p['rueckfrage_erlaubt'] for p in planner_inputs]==[True,True,False]
        assert planner_inputs[2]['verlauf'][1]=={'role':'assistant','content':'Von welcher Stelle bekommt Ihre Mutter ihre Pension?'}
        turns=client.get('/api/v1/chat/history').json()['turns']
        assert [t['antwort']['status'] for t in turns]==['rueckfrage','rueckfrage','belegt']


def test_planner_failure_falls_back_to_plain_search(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path);configure(monkeypatch)
    def handle(request):
        body=json.loads(request.content)
        if body.get('stream'):
            return httpx.Response(200,text='data: '+json.dumps({'choices':[{'index':0,'delta':{'content':'Ok.'},
                'finish_reason':'stop'}]})+'\n\ndata: [DONE]\n\n',headers={'Content-Type':'text/event-stream'})
        if body['response_format']['json_schema']['name']=='lotse_plan':
            return httpx.Response(200,json={'choices':[{'message':{'content':'{not json'},'finish_reason':'stop'}]})
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'x','quellen_id':'Q1',
            'beleg':'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(FixtureExecutor(),azure_transport=httpx.MockTransport(handle)),base_url='https://testserver') as client:
        headers=start(client)
        events=parse_events(client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Rehabilitation'}).text)
        result=next(e['data'] for e in events if e['event']=='result')
        assert result['status']=='belegt' and result['vorschlaege']==[]
        assert events[-1]['data']=={'ok':True}


def parse_events(text):
    result=[]
    for block in text.replace('\r\n','\n').split('\n\n'):
        fields={}
        for line in block.splitlines():
            if line.startswith(('event:','data:')):
                key,value=line.split(':',1);fields[key]=value.strip()
        if 'data' in fields:
            fields['data']=json.loads(fields['data']);result.append(fields)
    return result


def test_stream_error_is_sanitized_and_never_saved(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path);configure(monkeypatch)
    def handle(request):
        return httpx.Response(401,json={'error':'secret-never-publish'})
    with TestClient(create_app(FixtureExecutor(),azure_transport=httpx.MockTransport(handle)),base_url='https://testserver') as client:
        headers=start(client)
        r=client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Rehabilitation'})
        assert 'secret-never-publish' not in r.text
        events=parse_events(r.text)
        assert any(e['event']=='error' for e in events)
        assert events[-1]['event']=='done'
        assert client.get('/api/v1/chat/history').json()['turns']==[]


def test_clear_revokes_cookie_and_old_csrf(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path)
    with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as client:
        headers=start(client)
        cookie=client.cookies.get('sv_demo')
        r=client.delete('/api/v1/demo/session',headers=headers)
        assert r.status_code==200, r.text
        assert not client.cookies.get('sv_demo')
        client.cookies.set('sv_demo',cookie,domain='testserver.local',path='/')
        assert client.get('/api/v1/chat/history').status_code==401
        assert client.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'},headers=headers).status_code==401


def test_partial_stream_failure_discards_history_and_input_errors_do_not_echo(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path);configure(monkeypatch)
    def handle(request):
        body=json.loads(request.content)
        if body.get('stream'):
            return httpx.Response(200,text='data: '+json.dumps({'choices':[{'index':0,
                'delta':{'content':'Nur vorläufig'},'finish_reason':None}]})+'\n\n',
                headers={'Content-Type':'text/event-stream'})
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Ignored','quellen_id':'Q1',
            'beleg':'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(FixtureExecutor(),azure_transport=httpx.MockTransport(handle)),base_url='https://testserver') as client:
        headers=start(client)
        invalid=client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Reha','password':'must-not-echo'})
        assert invalid.status_code==400 and 'must-not-echo' not in invalid.text
        r=client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Rehabilitation'})
        events=parse_events(r.text)
        assert any(e['event']=='explanation_delta' for e in events)
        assert any(e['event']=='error' for e in events)
        assert not any(e['event']=='result' for e in events)
        assert client.get('/api/v1/chat/history').json()['turns']==[]
        assert client.app.state.demo.busy==set()


def test_closed_stream_does_not_save_turn_and_releases_busy_session(monkeypatch,tmp_path):
    import asyncio
    from backend.models import QuestionRequest
    enable(monkeypatch,tmp_path);configure(monkeypatch)
    def handle(request):
        body=json.loads(request.content)
        if body.get('stream'):
            return httpx.Response(200,text='data: '+json.dumps({'choices':[{'index':0,
                'delta':{'content':'First provisional chunk'},'finish_reason':None}]})+'\n\n',
                headers={'Content-Type':'text/event-stream'})
        return response({'weiss_ich_nicht':False,'aussagen':[{'text':'Ignored','quellen_id':'Q1',
            'beleg':'Zuständiger Sozialversicherungsträger: ÖGK.'}]})
    with TestClient(create_app(FixtureExecutor(),azure_transport=httpx.MockTransport(handle)),base_url='https://testserver') as client:
        start(client)
        demo=client.app.state.demo
        principal=demo.store.resolve(client.cookies.get('sv_demo'))
        class Request:
            async def is_disconnected(self):
                return False
        async def run():
            demo.busy.add(principal)
            stream=demo.events(Request(),QuestionRequest(frage='Rehabilitation'),principal)
            async for chunk in stream:
                if 'event: explanation_delta' in chunk:
                    await stream.aclose()
                    break
        asyncio.run(run())
        assert demo.busy==set()
        assert demo.store.history(principal)==[]


def test_second_stream_rejected_while_first_active(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path)
    with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as client:
        headers=start(client)
        demo=client.app.state.demo
        principal=demo.store.resolve(client.cookies.get('sv_demo'))
        demo.busy.add(principal)
        r=client.post('/api/v1/chat/stream',headers=headers,json={'frage':'Rehabilitation'})
        assert r.status_code==409


def test_failed_private_cleanup_leaves_session_available_for_retry(monkeypatch,tmp_path):
    import threading
    from types import SimpleNamespace
    from backend.runtime import LibraryRuntime
    enable(monkeypatch,tmp_path)
    class Private:
        attempts=0
        def delete_session(self,principal):
            self.attempts+=1
            if self.attempts==1:
                raise RuntimeError('private diagnostic must never leak')
            return 0
    runtime=LibraryRuntime(SimpleNamespace(private=Private(),lock=threading.Lock()))
    with TestClient(create_app(runtime),base_url='https://testserver') as client:
        headers=start(client)
        token=client.cookies.get('sv_demo')
        failed=client.delete('/api/v1/demo/session',headers=headers)
        assert failed.status_code==503
        assert 'private diagnostic' not in failed.text
        assert client.app.state.demo.store.resolve(token) is not None
        assert client.delete('/api/v1/demo/session',headers=headers).status_code==200
        assert client.app.state.demo.store.resolve(token) is None


def test_disconnect_before_response_headers_releases_session(monkeypatch,tmp_path):
    import asyncio
    import pytest
    from starlette.requests import Request, ClientDisconnect
    enable(monkeypatch,tmp_path)
    with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as client:
        headers=start(client)
        demo=client.app.state.demo
        cookie=client.cookies.get('sv_demo')
        principal=demo.store.resolve(cookie)
        endpoint=next(route.endpoint for route in client.app.routes if getattr(route,'path','')=='/api/v1/chat/stream')
        async def run():
            scope={'type':'http','asgi':{'spec_version':'2.4'},'method':'POST','path':'/api/v1/chat/stream',
                'query_string':b'','scheme':'https','server':('testserver',443),'client':('127.0.0.1',1),
                'headers':[(b'cookie',('sv_demo='+cookie).encode()),(b'origin',ORIGIN['Origin'].encode()),
                    (b'x-csrf-token',headers['X-CSRF-Token'].encode()),(b'content-type',b'application/json')]}
            async def receive():
                return {'type':'http.request','body':b'{"frage":"Rehabilitation"}','more_body':False}
            async def disconnected_send(message):
                assert message['type']=='http.response.start'
                raise OSError('Connection closed before headers')
            response=await endpoint(Request(scope,receive))
            assert principal in demo.busy
            with pytest.raises(ClientDisconnect):
                await response(scope,receive,disconnected_send)
            return response
        previous=asyncio.run(run())
        assert demo.busy==set()
        # An already released response must not clear a subsequent request.
        demo.busy.add(principal)
        previous.release()
        assert principal in demo.busy
        demo.busy.discard(principal)
        assert demo.store.history(principal)==[]


def test_switching_chats_keeps_session_and_restores_each_chat(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path)
    with TestClient(create_app(FixtureExecutor()),base_url='https://testserver') as client:
        headers=start(client)
        cookie=client.cookies.get('sv_demo')
        assert client.put('/api/v1/demo/chat',json={'chat':'chat-a'}).status_code==403
        assert client.put('/api/v1/demo/chat',headers=headers,json={'chat':'a/b'}).status_code==400
        assert client.put('/api/v1/demo/chat',headers=headers,json={'chat':'chat-a','x':1}).status_code==400
        r=client.put('/api/v1/demo/chat',headers=headers,json={'chat':'chat-a'})
        assert r.status_code==200 and r.json()=={'chat':'chat-a'}
        from backend.demo_store import DemoStore
        store=DemoStore(tmp_path/'demo.sqlite')
        try:
            principal=store.resolve(cookie)
            store.append(principal,'Reha?',{'status':'belegt','antwort':'A'})
        finally:
            store.close()
        assert len(client.get('/api/v1/chat/history').json()['turns'])==1
        # A new chat: same cookie, empty history; the old chat comes back on return.
        assert client.put('/api/v1/demo/chat',headers=headers,json={'chat':'chat-b'}).status_code==200
        assert client.cookies.get('sv_demo')==cookie
        assert client.get('/api/v1/chat/history').json()['turns']==[]
        assert client.put('/api/v1/demo/chat',headers=headers,json={'chat':'chat-a'}).status_code==200
        assert [t['frage'] for t in client.get('/api/v1/chat/history').json()['turns']]==['Reha?']
        r=client.delete('/api/v1/demo/chat/chat-a',headers=headers)
        assert r.status_code==200 and r.json()=={'deleted':True}
        assert client.get('/api/v1/chat/history').json()['turns']==[]
        assert client.get('/api/v1/demo/session').status_code==200
        assert client.delete('/api/v1/demo/chat/chat-a').status_code==403


def test_sent_documents_are_listed_newest_first_and_removed_with_the_session(monkeypatch,tmp_path):
    enable(monkeypatch,tmp_path)
    executor=FixtureExecutor()
    with TestClient(create_app(executor),base_url='https://testserver') as client:
        assert client.get('/api/v1/documents/sent').status_code==401
        headers=start(client)
        assert client.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'},headers=headers).status_code==200
        principal=executor.calls[-1][2]
        demo=client.app.state.demo
        stelle={'institution':'PVA','empfaenger':'Pensionsversicherungsanstalt, 1020 Wien','kanal':'post'}
        first=demo.forms.send(principal,{'schritt':'senden','form_id':'pva_pflegegeld','titel':'Antrag auf Pflegegeld',
                                         'draft_id':'d_0123456789abcdef','stelle':stelle})
        assert 'nichts wirklich an die PVA' in first.antwort
        demo.forms.send(principal,{'schritt':'senden','form_id':'sv_reha_kur_antrag','titel':'Reha-Antrag'})
        r=client.get('/api/v1/documents/sent')
        assert r.status_code==200 and r.headers['cache-control']=='no-store'
        documents=r.json()['documents']
        assert [d['titel'] for d in documents]==['Reha-Antrag','Antrag auf Pflegegeld']
        assert 'pdf_url' not in documents[0] and documents[0]['institution']=='zuständige Stelle'
        assert documents[1]['pdf_url']=='/api/v1/drafts/d_0123456789abcdef/pdf'
        assert documents[1]['status']=='Demo-Übermittlung' and documents[1]['kanal']=='post'
        assert client.delete('/api/v1/demo/session',headers=headers).status_code==200
        assert demo.store.sent_documents(principal)==[]
