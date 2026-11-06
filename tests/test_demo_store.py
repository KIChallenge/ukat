"""Browser-scoped synthetic conversations, with no reusable credentials at rest."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import sqlite3

import pytest

from backend.demo_store import DemoStore


def test_sessions_are_independent_and_only_hashed_credentials_are_persisted(tmp_path):
    path = tmp_path / 'demo.sqlite'
    store = DemoStore(path)
    try:
        token, csrf, principal = store.create()
        other_token, other_csrf, other_principal = store.create()
        assert len(token) >= 40 and len(csrf) >= 40
        assert len({token, csrf, principal, other_token, other_csrf, other_principal}) == 6
        assert store.resolve(token) == principal
        assert store.is_active(principal)
        assert not store.is_active('forged-principal')
        assert store.resolve(other_token) == other_principal
        assert store.csrf_valid(token, csrf)
        assert not store.csrf_valid(token, other_csrf)
        assert not store.csrf_valid(other_token, csrf)
        assert store.resolve('forged-token') is None
        assert store.resolve(principal) is None
        assert not store.csrf_valid('forged-token', csrf)
        assert store.append(principal, 'Rehabilitation?', {'antwort': 'Originalbeleg'})
        assert store.history(other_principal) == []
    finally:
        store.close()
    raw = path.read_bytes()
    for secret in (token, csrf, other_token, other_csrf):
        assert secret.encode() not in raw
        assert hashlib.sha256(secret.encode()).hexdigest().encode() in raw


def test_history_is_durable_and_returns_detached_completed_pairs(tmp_path):
    path = tmp_path / 'demo.sqlite'
    store = DemoStore(path)
    token, csrf, principal = store.create()
    answer = {'status': 'belegt', 'quellen': [{'citation': '§ 4 BPGG'}]}
    assert store.append(principal, 'Pflegegeld?', answer)
    answer['quellen'][0]['citation'] = 'Changed by caller'
    store.close()
    reopened = DemoStore(path)
    try:
        assert reopened.resolve(token) == principal
        assert reopened.csrf_valid(token, csrf)
        expected = [{'frage': 'Pflegegeld?', 'antwort': {
            'status': 'belegt', 'quellen': [{'citation': '§ 4 BPGG'}]}}]
        assert reopened.history(principal) == expected
        reopened.history(principal)[0]['antwort']['quellen'].clear()
        assert reopened.history(principal) == expected
    finally:
        reopened.close()


def test_history_keeps_only_last_thirty_completed_pairs(tmp_path):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        for index in range(35):
            assert store.append(principal, f'Frage {index}', {'antwort': index})
        history = store.history(principal)
        assert len(history) == 30
        assert [h['antwort']['antwort'] for h in history] == list(range(5, 35))
    finally:
        store.close()


def test_absolute_expiry_cannot_be_extended_by_use_or_csrf_rotation(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr('backend.demo_store._now', lambda: clock[0])
    path = tmp_path / 'demo.sqlite'
    store = DemoStore(path)
    try:
        token, _, principal = store.create()
        clock[0] += 30 * 86400 - 1
        assert store.resolve(token) == principal
        assert store.append(principal, 'Noch eine Frage', {'antwort': 'Beleg'})
        csrf = store.rotate_csrf(token)
        assert csrf and store.csrf_valid(token, csrf)
        clock[0] += 1
        assert store.resolve(token) is None
        assert not store.is_active(principal)
        assert not store.csrf_valid(token, csrf)
        assert store.rotate_csrf(token) is None
        assert store.history(principal) == []
        assert not store.append(principal, 'Zu spät', {'antwort': 'Kein neuer Verlauf'})
        assert store.revoke(token) is None
    finally:
        store.close()
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM demo_turns').fetchone()[0] == 0


def test_revocation_removes_history_and_never_recreates_a_principal(tmp_path):
    path = tmp_path / 'demo.sqlite'
    first = DemoStore(path)
    second = DemoStore(path)
    try:
        token, csrf, principal = first.create()
        other_token, _, other_principal = first.create()
        assert first.append(principal, 'Synthetische Frage', {'antwort': 'Alte Antwort'})
        assert second.revoke(token) == principal
        assert first.resolve(token) is None
        assert not first.is_active(principal)
        assert not first.csrf_valid(token, csrf)
        assert first.history(principal) == []
        assert not first.append(principal, 'Verspätete Generierung', {'antwort': 'Nicht speichern'})
        assert first.revoke(token) is None
        assert first.resolve(other_token) == other_principal
    finally:
        first.close()
        second.close()


def test_csrf_rotation_invalidates_previous_token(tmp_path):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        token, original, principal = store.create()
        replacement = store.rotate_csrf(token)
        assert replacement and replacement != original
        assert not store.csrf_valid(token, original)
        assert store.csrf_valid(token, replacement)
        assert store.resolve(token) == principal
    finally:
        store.close()


@pytest.mark.parametrize('question,answer', [
    ('x' * 501, {'antwort': 'Beleg'}),
    ('', {'antwort': 'Beleg'}),
    ('   ', {'antwort': 'Beleg'}),
    ('Frage', {'antwort': 'ä' * 17000}),
    ('Frage', {'antwort': float('nan')}),
    ('Frage', {'antwort': object()}),
    ('Frage', ['not an answer object']),
    ('Frage', {'antwort': '\ud800'}),
])
def test_invalid_or_oversized_turns_are_not_saved(tmp_path, question, answer):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        assert not store.append(principal, question, answer)
        assert store.history(principal) == []
    finally:
        store.close()


def test_exact_limits_are_accepted_and_answer_limit_counts_utf8_bytes(tmp_path):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        # Compact JSON {"a":"..."} adds eight bytes.
        assert store.append(principal, 'x' * 500, {'a': 'x' * (32768 - 8)})
        assert not store.append(principal, 'Frage', {'a': 'x' * (32768 - 7)})
        assert len(store.history(principal)) == 1
    finally:
        store.close()


def test_concurrent_writes_across_connections_remain_bounded(tmp_path):
    path = tmp_path / 'demo.sqlite'
    stores = [DemoStore(path), DemoStore(path)]
    try:
        _, _, principal = stores[0].create()
        def write(index):
            return stores[index % 2].append(principal, f'Frage {index}', {'antwort': index})
        with ThreadPoolExecutor(max_workers=8) as pool:
            assert all(pool.map(write, range(80)))
        history = stores[0].history(principal)
        assert len(history) == 30
        assert len({h['frage'] for h in history}) == 30
    finally:
        for store in stores:
            store.close()


def test_session_limit_purges_expired_before_admitting_a_new_browser(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr('backend.demo_store._now', lambda: clock[0])
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        for _ in range(500):
            store.create()
        with pytest.raises(ValueError):
            store.create()
        clock[0] += 30 * 86400
        token, _, principal = store.create()
        assert store.resolve(token) == principal
    finally:
        store.close()


def test_session_cap_is_atomic_across_store_connections(tmp_path):
    path = tmp_path / 'demo.sqlite'
    stores = [DemoStore(path), DemoStore(path)]
    try:
        for _ in range(499):
            stores[0].create()
        def create(index):
            try:
                return stores[index].create()
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, range(2)))
        assert sum(result is not None for result in results) == 1
        with sqlite3.connect(path) as db:
            assert db.execute('SELECT count(*) FROM demo_sessions').fetchone()[0] == 500
    finally:
        for store in stores:
            store.close()


@pytest.mark.parametrize('invalid', [None, 42, b'cookie', '', '\ud800', 'x' * 129])
def test_invalid_credentials_are_rejected_without_echoing_or_database_errors(tmp_path, invalid):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        token, csrf, _ = store.create()
        assert store.resolve(invalid) is None
        assert store.revoke(invalid) is None
        assert store.rotate_csrf(invalid) is None
        assert not store.csrf_valid(invalid, csrf)
        assert not store.csrf_valid(token, invalid)
        assert not store.is_active(invalid)
        assert store.history(invalid) == []
        assert not store.append(invalid, 'Frage', {'antwort': 'Beleg'})
    finally:
        store.close()


def test_switching_chats_parks_and_restores_history_plan_and_form_flow(tmp_path):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        _, _, other = store.create()
        assert store.switch_chat(principal, 'chat-a')
        assert store.append(principal, 'Reha nach dem Spital?', {'antwort': 'A'})
        assert store.save_plan(principal, {'titel': 'Reha', 'steps': []})
        store.save_form_flow(principal, {'form_id': 'reha', 'schritt': 1})

        # A new chat starts empty, the first chat is parked, not deleted.
        assert store.switch_chat(principal, 'chat-b')
        assert store.history(principal) == [] and store.plan(principal) is None
        assert store.form_flow(principal) is None
        assert store.append(principal, 'Arzttermin?', {'antwort': 'B'})

        assert store.switch_chat(principal, 'chat-a')
        assert store.history(principal) == [{'frage': 'Reha nach dem Spital?', 'antwort': {'antwort': 'A'}}]
        assert '"Reha"' in store.plan(principal)
        assert store.form_flow(principal) == {'form_id': 'reha', 'schritt': 1}
        assert store.switch_chat(principal, 'chat-a')  # idempotent
        assert len(store.history(principal)) == 1

        assert store.switch_chat(principal, 'chat-b')
        assert [t['frage'] for t in store.history(principal)] == ['Arzttermin?']
        # Other browsers never see or restore this session's chats.
        assert store.switch_chat(other, 'chat-a')
        assert store.history(other) == [] and store.plan(other) is None
    finally:
        store.close()


def test_forget_chat_deletes_only_that_conversation(tmp_path):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        store.switch_chat(principal, 'chat-a')
        store.append(principal, 'Reha?', {'antwort': 'A'})
        store.switch_chat(principal, 'chat-b')
        store.append(principal, 'Termin?', {'antwort': 'B'})
        assert store.forget_chat(principal, 'chat-b')
        assert store.history(principal) == []
        store.switch_chat(principal, 'chat-a')
        assert [t['frage'] for t in store.history(principal)] == ['Reha?']
        assert store.forget_chat(principal, 'chat-a')
        store.switch_chat(principal, 'chat-a')
        assert store.history(principal) == []
    finally:
        store.close()


@pytest.mark.parametrize('chat', ['', 'x' * 65, 'a/b', 'a b', None, 3])
def test_invalid_chat_ids_are_rejected(tmp_path, chat):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        assert not store.switch_chat(principal, chat)
        assert not store.forget_chat(principal, chat)
        assert not store.switch_chat('forged-principal', 'chat-a')
    finally:
        store.close()


def test_parked_chats_are_bounded(tmp_path):
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        for index in range(15):
            store.switch_chat(principal, f'chat-{index}')
            store.append(principal, f'Frage {index}', {'antwort': str(index)})
        store.switch_chat(principal, 'leer')
        count = store.conn.execute('SELECT count(*) FROM demo_parked_chats').fetchone()[0]
        assert count == 10
    finally:
        store.close()


def test_switching_chats_parks_and_restores_the_appointment_flow(tmp_path):
    """Integration of per-chat conversations (fix/neuer-chat-ki-label) with the appointment flow (fix/arzttermin)."""
    store = DemoStore(tmp_path / 'demo.sqlite')
    try:
        _, _, principal = store.create()
        assert store.switch_chat(principal, 'chat-a')
        store.save_appointment_flow(principal, {'art': 'hausarzt', 'ort': 'Graz'})
        assert store.switch_chat(principal, 'chat-b')
        assert store.appointment_flow(principal) is None
        assert store.switch_chat(principal, 'chat-a')
        assert store.appointment_flow(principal) == {'art': 'hausarzt', 'ort': 'Graz'}
        assert store.forget_chat(principal, 'chat-a') and store.appointment_flow(principal) is None
    finally:
        store.close()
