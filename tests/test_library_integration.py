"""Real sv-knowledge + SQLite + embedded Qdrant; no network or model fixtures."""
from dataclasses import replace
import pymupdf
from sv_knowledge.forms.registry import load_form
import json
import pytest

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.runtime import LibraryRuntime
from tests.test_tools import call
from sv_knowledge import db
from sv_knowledge.build import _insert_units
from sv_knowledge.chunking import chunk_unit
from sv_knowledge.config import load_settings
from sv_knowledge.model import Unit
from sv_knowledge.qdrant_index import index
from sv_knowledge.sparse import build_vocabulary
from sv_knowledge.tools import KnowledgeService


@pytest.mark.parametrize('auth_mode',['bearer','demo'])
def test_real_library_search_reader_inventory_and_private_boundary(tmp_path,monkeypatch,auth_mode):
    settings=replace(load_settings(),var_dir=tmp_path,db_path=tmp_path/'knowledge.sqlite',
        embeddings_cache_path=tmp_path/'embeddings.sqlite',qdrant_path=tmp_path/'qdrant',
        collection_alias='backend_test',voyage_api_key=None)
    text='Medizinische Rehabilitation wird im Anschluss an die Krankenbehandlung angeboten.'
    unit=Unit(unit_key='page:oegk_serviceratgeber_2026:1',source_type='guide',source_id='oegk_serviceratgeber_2026',unit='PAGE',
        number='1',citation='Test-Ratgeber, S. 1',title='Test-Ratgeber',text=text,
        blocks=[(0,len(text))],sort_key='PAGE:00001',
        extra={'printed_pages':'1','page_count':1,'as_of':'2026-01-01'})
    conn=db.create(settings.db_path)
    conn.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)',('oegk_serviceratgeber_2026','guide','Test-Ratgeber',
        'Test-Ratgeber','guide.pdf',1,'2026-01-01','at','[]'))
    _insert_units(conn,[unit])
    conn.executemany('INSERT INTO chunks VALUES (?,?,?,?,?)',[
        (c.chunk_id,c.unit_key,c.ordinal,c.start,c.end) for c in chunk_unit(unit)])
    conn.executemany('INSERT INTO sparse_vocabulary VALUES (?)',[(w,) for w in build_vocabulary([text],min_count=1)])
    conn.executemany('INSERT INTO meta VALUES (?,?)',[('build_id','backendtest00001'),('eko_as_of','2026-01-01')])
    conn.commit();conn.close()
    index(settings,dense='off',log=lambda *_:None)
    service=KnowledgeService(settings)
    # Real AcroForm and registry, using synthetic values only.
    (tmp_path/'forms').mkdir()
    template=tmp_path/'forms/pva_pflegegeld.pdf'
    doc=pymupdf.open(); page=doc.new_page()
    widget=pymupdf.Widget(); widget.field_name='Name'
    widget.field_type=pymupdf.PDF_WIDGET_TYPE_TEXT
    widget.rect=pymupdf.Rect(20,20,250,50)
    page.add_widget(widget); doc.save(template); doc.close()
    form=load_form({'form_id':'pva_pflegegeld','title':'Synthetic test form',
        'file':'synthetic.pdf','authority':'pva'},
        {'purpose':'Synthetic only','benefit_ids':['pflegegeld'],
         'submission':{'channels':['post']},'attachments':[],
         'sections':[{'id':'person','title':'Personal details','fields':['Name']}],
         'fields':{'Name':{'key':'person.family_name','required':True}}},template)
    service.form_registry['pva_pflegegeld']=form
    runtime=LibraryRuntime(service)
    monkeypatch.setenv('SV_PRIVATE_TOOL_TOKEN','private-test-token')
    if auth_mode=='demo':
        monkeypatch.setenv('SV_DEMO_ENABLED','true')
        monkeypatch.setenv('SV_DEMO_DB',str(tmp_path/'demo.sqlite'))
        monkeypatch.setenv('SV_CORS_ORIGINS','["https://testserver"]')
    try:
        with TestClient(create_app(runtime,telemetry_path=tmp_path/'queries.sqlite'),base_url='https://testserver') as client:
            result=client.post('/api/v1/tools/search_knowledge',json={'query':'Rehabilitation'})
            assert result.status_code==200
            passage=result.json()['results'][0]
            assert passage['citation']=='Test-Ratgeber, S. 1'
            assert passage['content'] in text
            mcp=call(client,'search_knowledge',{'query':'Rehabilitation'})
            assert mcp['structuredContent']==result.json()
            read=client.post('/v1/tools/'+passage['read']['tool'],json=passage['read']['args'])
            assert read.status_code==200 and read.json()['content']==text
            assert client.post('/v1/tools/list_sources',json={}).json()['sources'][0]['source_id']=='oegk_serviceratgeber_2026'
            assert client.get('/health').json()['knowledge_ready'] is True
            headers={'Authorization':'Bearer private-test-token'}
            if auth_mode=='demo':
                session=client.post('/api/v1/demo/session',headers={'Origin':'https://testserver'},json={'synthetic_only':True})
                assert session.status_code==200
                headers={'Origin':'https://testserver','X-CSRF-Token':session.json()['csrf_token']}
                embedding_calls=[]
                class NoEmbedding:
                    def embed(self,*args):
                        embedding_calls.append(args)
                        raise AssertionError('Demo search must never call Voyage')
                service.embedder=NoEmbedding();service.dense_available=True
                searched=client.post('/api/v1/tools/search_knowledge',headers=headers,json={'query':'Rehabilitation'})
                assert searched.status_code==200 and searched.json()['source_status']['guide']['mode']=='keyword'
                assert embedding_calls==[]
                mixed=client.post('/api/v1/tools/search_knowledge',headers={**headers,'Authorization':'Bearer private-test-token'},json={'query':'Rehabilitation'})
                assert mixed.status_code==200 and embedding_calls==[]
                cookie=client.cookies.get('sv_demo')
                client.cookies.set('sv_demo','forged-token',domain='testserver.local',path='/')
                assert client.post('/api/v1/tools/search_knowledge',headers=headers,json={'query':'Rehabilitation'}).status_code==401
                assert client.post('/api/v1/frage',headers=headers,json={'frage':'Rehabilitation'}).status_code==401
                assert embedding_calls==[]
                client.cookies.set('sv_demo',cookie,domain='testserver.local',path='/')
                service.embedder=None;service.dense_available=False
            result=client.post('/api/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld',
                'values':[{'key':'person.family_name','value':'SyntheticSurname','origin':'user_stated'}]},headers=headers)
            assert result.status_code==200, result.text
            draft=result.json()
            download=client.get('/api/v1/drafts/'+draft['file']['file_ref']+'/pdf',headers=headers)
            assert download.status_code==200
            if auth_mode=='demo':
                with TestClient(create_app(runtime,telemetry_path=tmp_path/'other-queries.sqlite'),base_url='https://testserver') as other:
                    other_session=other.post('/api/v1/demo/session',headers={'Origin':'https://testserver'},json={'synthetic_only':True})
                    assert other_session.status_code==200
                    assert other.get('/api/v1/drafts/'+draft['file']['file_ref']+'/pdf').status_code==404
            from sv_knowledge.forms.pdf import read_values
            assert read_values(download.content)['Name']=='SyntheticSurname'
            profile=client.post('/api/v1/tools/get_profile',json={},headers=headers)
            assert profile.status_code==200
            assert profile.json()['persons'][0]['person_id']=='self'
            document=pymupdf.open(); page=document.new_page()
            page.insert_text((30,30),'7. Empfehlungen\nPflegegeld soll beantragt werden.')
            data=document.tobytes();document.close()
            assert client.post('/api/v1/documents',files={'file':('synthetic.pdf',data,'application/pdf')}).status_code==(403 if auth_mode=='demo' else 401)
            upload=client.post('/api/v1/documents',headers=headers,
                files={'file':('synthetic.pdf',data,'application/pdf')})
            assert upload.status_code==200, upload.text
            document_id=upload.json()['document_id']
            extracted=client.post('/api/v1/tools/extract_document_facts',headers=headers,
                json={'document_id':document_id})
            assert extracted.status_code==200 and extracted.json()['facts']
            assert client.post('/api/v1/documents',headers=headers,
                files={'file':('bad.txt',b'not allowed','text/plain')}).status_code==415
            if auth_mode=='demo':
                token=client.cookies.get('sv_demo')
                principal=client.app.state.demo.store.resolve(token)
                assert client.delete('/api/v1/demo/session',headers=headers).status_code==200
                assert service.private.get_pdf(principal,draft['file']['file_ref']) is None
                assert client.get('/api/v1/drafts/'+draft['file']['file_ref']+'/pdf').status_code==401
            else:
                assert client.delete('/api/v1/session',headers=headers).status_code==200
                assert client.get('/api/v1/drafts/'+draft['file']['file_ref']+'/pdf',headers=headers).status_code==404
            assert b'SyntheticSurname' not in (tmp_path/'queries.sqlite').read_bytes()
            assert document_id.encode() not in (tmp_path/'queries.sqlite').read_bytes()
    finally:
        service.client.close();service.conn.close();service.private.conn.close()
