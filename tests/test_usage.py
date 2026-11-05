import json
import pytest
import sqlite3

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.fixtures import FixtureExecutor
from tests.test_assistant import configure


def azure_result(*,bad_finish=False,bad_usage=False):
    return httpx.Response(200,json={
        'choices':[{'finish_reason':'length' if bad_finish else 'stop',
                    'message':{'content':json.dumps({'weiss_ich_nicht':True,'aussagen':[]})}}],
        'usage':{'prompt_tokens':-3 if bad_usage else 35,'completion_tokens':15,'total_tokens':50,
                 'prompt_tokens_details':{'cached_tokens':10}}})


def test_answer_usage_is_real_and_logged_without_question_or_secrets(tmp_path,monkeypatch):
    configure(monkeypatch)
    path=tmp_path/'usage.sqlite'
    with TestClient(create_app(FixtureExecutor(),telemetry_path=path,
        azure_transport=httpx.MockTransport(lambda r:azure_result()))) as c:
        result=c.post('/api/v1/frage',json={'frage':'Rehabilitation SecretSurname'})
        assert result.status_code==200
        usage=result.json()['usage']
        assert usage['model_calls']==1 and usage['measured_calls']==1
        assert usage['prompt_tokens']==35 and usage['completion_tokens']==15 and usage['total_tokens']==50
        assert usage['cached_prompt_tokens']==10 and usage['cost_usd'] is None
        stats=c.get('/api/v1/statistik').json()['ki_nutzung']
        assert stats['antworten']==1 and stats['modell_aufrufe']==1 and stats['total_tokens']==50
    raw=path.read_bytes()
    assert b'SecretSurname' not in raw and b'test-secret-not-in-results' not in raw
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT total_tokens FROM answer_usage').fetchone()==(50,)


def test_billed_tokens_survive_invalid_model_output(tmp_path,monkeypatch):
    configure(monkeypatch)
    with TestClient(create_app(FixtureExecutor(),telemetry_path=tmp_path/'usage.sqlite',
        azure_transport=httpx.MockTransport(lambda r:azure_result(bad_finish=True)))) as c:
        assert c.post('/api/v1/frage',json={'frage':'Rehabilitation'}).status_code==502
        stats=c.get('/api/v1/statistik').json()['ki_nutzung']
        assert stats['modell_aufrufe']==1 and stats['total_tokens']==50


def test_invalid_provider_usage_is_unknown_not_fabricated(tmp_path,monkeypatch):
    configure(monkeypatch)
    with TestClient(create_app(FixtureExecutor(),telemetry_path=tmp_path/'usage.sqlite',
        azure_transport=httpx.MockTransport(lambda r:azure_result(bad_usage=True)))) as c:
        usage=c.post('/api/v1/frage',json={'frage':'Rehabilitation'}).json()['usage']
        assert usage['model_calls']==1 and usage['measured_calls']==0
        assert usage['total_tokens'] is None


def test_no_evidence_uses_zero_model_tokens(tmp_path,monkeypatch):
    configure(monkeypatch)
    def forbidden(_): raise AssertionError('Model must not be called')
    with TestClient(create_app(FixtureExecutor(),telemetry_path=tmp_path/'usage.sqlite',
        azure_transport=httpx.MockTransport(forbidden))) as c:
        usage=c.post('/api/v1/frage',json={'frage':'Quantenphysik'}).json()['usage']
        assert usage['model_calls']==0 and usage['total_tokens']==0


@pytest.mark.parametrize('payload',[[],{'choices':[None]},{'choices':['invalid-choice']}])
def test_malformed_azure_envelopes_are_sanitised_502(payload,monkeypatch):
    configure(monkeypatch)
    with TestClient(create_app(FixtureExecutor(),
        azure_transport=httpx.MockTransport(lambda r:httpx.Response(200,json=payload)))) as c:
        result=c.post('/api/v1/frage',json={'frage':'Rehabilitation'})
        assert result.status_code==502
        assert set(result.json())=={'detail'}
