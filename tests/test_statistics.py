import json

from fastapi.testclient import TestClient

from backend.main import create_app
from tests.test_tools import store_with_sources, call


def test_statistics_record_rest_and_mcp_without_personal_data(tmp_path):
    store = store_with_sources(tmp_path)
    with TestClient(create_app(store)) as client:
        question = 'Anna Müller, SV 1234010190, geboren 01.01.1990, braucht Rehabilitation'
        client.post('/api/v1/leistungen/suche', json={'query': question})
        call(client, 'antrag_vorbereiten', {'anliegen': 'Quantenphysik für Max Mustermann 12.03.1980'})
        response = client.get('/api/v1/statistik')
        assert response.status_code == 200
        stats = response.json()
        assert stats['gesamt'] == 2
        assert stats['ohne_treffer'] == 1
        assert stats['wissensluecken'][0]['anzahl'] == 1
        assert stats['themen']
        assert stats['letzte_abfragen'][0]['zeitpunkt']
        serialized = json.dumps(stats, ensure_ascii=False)
        for secret in ['Anna', 'Müller', 'Max', 'Mustermann', '1234010190', '01.01.1990', '12.03.1980', 'Quantenphysik']:
            assert secret not in serialized
        with store.connect() as db:
            rows = db.execute('SELECT * FROM abfrageprotokoll').fetchall()
            assert len(rows) == 2
            assert 'Anna' not in str([tuple(r) for r in rows])


def test_statistics_empty_and_duplicate_gaps_are_aggregated(tmp_path):
    with TestClient(create_app(store_with_sources(tmp_path))) as client:
        assert client.get('/api/v1/statistik').json()['gesamt'] == 0
        for _ in range(2):
            client.post('/api/v1/leistungen/suche', json={'query': 'Marsbewohner'})
        stats = client.get('/api/v1/statistik').json()
        assert stats['wissensluecken'][0]['anzahl'] == 2
        assert stats['gesamt'] == 2
