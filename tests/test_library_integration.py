"""Real sv-knowledge + SQLite + embedded Qdrant; no network or model fixtures."""
from dataclasses import replace
import json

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


def test_real_library_search_reader_inventory_and_private_boundary(tmp_path,monkeypatch):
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
    runtime=LibraryRuntime(service)
    monkeypatch.setenv('SV_PRIVATE_TOOL_TOKEN','private-test-token')
    try:
        with TestClient(create_app(runtime,telemetry_path=tmp_path/'queries.sqlite')) as client:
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
            not_implemented=client.post('/v1/tools/prefill_form',json={'form_id':'pva_pflegegeld'},
                headers={'Authorization':'Bearer private-test-token'})
            assert not_implemented.status_code==404
            assert 'not available' in not_implemented.json()['error']['message']
    finally:
        service.client.close();service.conn.close()
