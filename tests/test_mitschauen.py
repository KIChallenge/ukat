import json
from contextlib import ExitStack

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend import mitschauen
from backend.mitschauen import einhaengen

CODE='ABCD2345'


@pytest.fixture
def client():
    app=FastAPI()
    einhaengen(app)
    with TestClient(app) as c:
        yield c


def pfad(rolle,code=CODE):
    return f'/api/v1/mitschauen/{code}/{rolle}'


def test_relays_bytes_both_ways_with_slot(client):
    with client.websocket_connect(pfad('gastgeber')) as host:
        with client.websocket_connect(pfad('zuschauer')) as viewer:
            viewer.send_bytes(b'\x01hallo')
            empfangen=host.receive_bytes()
            platz=empfangen[0]
            assert empfangen[1:]==b'\x01hallo'
            host.send_bytes(bytes([platz])+b'\x01antwort')
            assert viewer.receive_bytes()==b'\x01antwort'
        assert json.loads(host.receive_text())=={'weg':platz}


def test_viewer_without_host_is_rejected(client):
    with pytest.raises(WebSocketDisconnect) as fehler:
        with client.websocket_connect(pfad('zuschauer')):
            pass
    assert fehler.value.code==4404


def test_invalid_code_is_rejected(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(pfad('gastgeber','abc')):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(pfad('zuschauer','ABCD234O')):
            pass


def test_host_can_disconnect_viewer(client):
    with client.websocket_connect(pfad('gastgeber')) as host:
        with client.websocket_connect(pfad('zuschauer')) as viewer:
            viewer.send_bytes(b'x')
            platz=host.receive_bytes()[0]
            host.send_text(json.dumps({'zu':platz}))
            with pytest.raises(WebSocketDisconnect):
                viewer.receive_bytes()


def test_host_leaving_ends_viewers_and_room(client):
    with client.websocket_connect(pfad('gastgeber')) as host, \
            client.websocket_connect(pfad('zuschauer')) as viewer:
        viewer.send_bytes(b'x')
        host.receive_bytes()
        host.close()
        with pytest.raises(WebSocketDisconnect) as fehler:
            viewer.receive_bytes()
        assert fehler.value.code==4410
    assert client.app.state.mitschauen.raeume=={}


def test_oversized_viewer_frame_closes_viewer(client):
    with client.websocket_connect(pfad('gastgeber')) as host:
        with client.websocket_connect(pfad('zuschauer')) as viewer:
            viewer.send_bytes(b'x'*(mitschauen.MAX_VOM_ZUSCHAUER+1))
            assert json.loads(host.receive_text())['weg']>0
            with pytest.raises(WebSocketDisconnect):
                viewer.receive_bytes()


def test_new_host_with_same_code_replaces_old_room(client):
    with client.websocket_connect(pfad('gastgeber')) as alt:
        with client.websocket_connect(pfad('gastgeber')) as neu:
            with pytest.raises(WebSocketDisconnect):
                alt.receive_bytes()
            with client.websocket_connect(pfad('zuschauer')) as viewer:
                viewer.send_bytes(b'y')
                assert neu.receive_bytes()[1:]==b'y'


def test_viewer_limit(client):
    with client.websocket_connect(pfad('gastgeber')), ExitStack() as stapel:
        for _ in range(mitschauen.MAX_ZUSCHAUER):
            stapel.enter_context(client.websocket_connect(pfad('zuschauer')))
        with pytest.raises(WebSocketDisconnect) as fehler:
            with client.websocket_connect(pfad('zuschauer')):
                pass
        assert fehler.value.code==4404


def test_diagnose_socket_answers_without_a_code():
    from fastapi.testclient import TestClient
    from backend.main import create_app
    from tests.fixtures import FixtureExecutor
    with TestClient(create_app(FixtureExecutor())) as client:
        with client.websocket_connect('/api/v1/mitschauen/diagnose') as ws:
            assert ws.receive_json()['diagnose'] == 'ok'
