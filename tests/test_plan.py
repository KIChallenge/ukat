"""Step plan: catalogue templates, validated model revisions, plan SSE event."""
import json

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.plan import MAX_STEPS, merge, templates_for_benefit, validate, with_artifacts
from tests.fixtures import EXAMPLES, FixtureExecutor, search_result
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, start

REHA = next(c['output'] for c in EXAMPLES['response_cases'] if c['tool'] == 'get_benefit' and 'error' not in c['output'])
FORM = {'sv_reha_kur_antrag': {'title': 'Antrag auf Rehabilitation'}}
QUOTE = 'Rehabilitation muss im Vorhinein beantragt werden.'


def templates():
    return templates_for_benefit(REHA, FORM)


def proposal(*steps):
    base = {'id': 'neu', 'kind': 'klaeren', 'titel': 'Schritt', 'status': 'open', 'zusammenfassung': '',
            'benefit_id': '', 'form_id': ''}
    return {'schritte': [{**base, **s} for s in steps]}


def test_catalogue_templates_follow_the_benefit_entry():
    steps = templates()
    assert [s['id'] for s in steps] == ['leistung:medizinische_rehabilitation', 'klaeren:medizinische_rehabilitation',
        'unterlagen:medizinische_rehabilitation', 'antrag:sv_reha_kur_antrag', 'erledigen:medizinische_rehabilitation']
    assert steps[3]['title'] == 'Antrag: Antrag auf Rehabilitation'
    assert all(s['status'] == 'open' and s['source'] == 'catalog' for s in steps)
    assert templates_for_benefit({'name': 'ohne id'}, {}) == []


def test_validation_keeps_shape_rules_but_lets_the_model_decide():
    plan = {'version': 0, 'steps': []}
    result = validate(proposal(
        {'id': 'leistung:medizinische_rehabilitation', 'kind': 'leistung', 'titel': 'Reha', 'status': 'done',
         'zusammenfassung': 'Sie haben die Reha als passenden Weg gewählt.'},
        {'id': 'antrag:sv_reha_kur_antrag', 'kind': 'antrag', 'titel': '', 'status': 'done', 'zusammenfassung': ''},
        {'id': 'neu', 'kind': 'klaeren', 'titel': 'Bundesland nennen', 'status': 'open',
         'benefit_id': 'erfunden', 'form_id': 'sv_reha_kur_antrag'},
        {'id': 'neu', 'kind': 'zaubern', 'titel': 'Unbekannte Art'},
        {'id': 'neu', 'kind': 'unterlagen', 'titel': 'Befund', 'zusammenfassung': 'Diagnose: Bandscheibe'},
        {'id': 'leistung:medizinische_rehabilitation', 'kind': 'leistung', 'titel': 'doppelt'},
    ), plan, templates())
    steps = result['steps']
    assert [s['id'] for s in steps] == ['leistung:medizinische_rehabilitation', 'antrag:sv_reha_kur_antrag',
                                        'agent-1', 'agent-2']
    assert steps[0]['status'] == 'done' and steps[0]['source'] == 'catalog'
    # done needs a summary; an empty title falls back to the catalogue title
    assert steps[1]['status'] == 'in_progress' and steps[1]['title'] == 'Antrag: Antrag auf Rehabilitation'
    # invented benefit ids are dropped, known form ids stay
    assert steps[2]['ref'] == {'form_id': 'sv_reha_kur_antrag'} and steps[2]['source'] == 'agent'
    # health details never reach a summary
    assert steps[3]['summary'] == ''
    assert result['version'] == 1


def test_validation_limits_and_fallback_merge():
    many = proposal(*[{'id': 'neu', 'titel': f'Schritt {i}'} for i in range(12)])
    assert len(validate(many, {'version': 0, 'steps': []}, [])['steps']) == MAX_STEPS
    try:
        validate({'schritte': []}, {'version': 0, 'steps': []}, templates())
        raise AssertionError('empty plan must be rejected')
    except ValueError:
        pass
    merged = merge({'version': 2, 'steps': templates()[:1]}, templates())
    assert merged['version'] == 3 and len(merged['steps']) == 5


def test_artifacts_come_from_the_session_store_only():
    plan = {'version': 1, 'steps': templates()}
    result = with_artifacts(plan, {'drafts': [{'draft_id': 'd_1', 'form_id': 'sv_reha_kur_antrag'},
                                              {'draft_id': 'd_2', 'form_id': 'andere'}],
                                   'documents': [{'document_id': 'doc_1', 'status': 'ready'}]})
    by_kind = {s['kind']: s['artifacts'] for s in result['steps']}
    assert by_kind['antrag'] == [{'type': 'draft_pdf', 'ref': 'd_1', 'label': 'PDF-Entwurf'}]
    assert by_kind['unterlagen'][0]['ref'] == 'doc_1'
    assert by_kind['leistung'] == []
    assert 'artifacts' not in plan['steps'][0]


class BenefitExecutor(FixtureExecutor):
    """Search returns a benefit passage, so the answer cites get_benefit."""
    def __call__(self, name, arguments, *, account_id=None):
        if name == 'search_knowledge':
            self.calls.append((name, arguments, account_id))
            result = search_result(arguments['query'], content=QUOTE)
            result['results'][0]['read'] = {'tool': 'get_benefit', 'args': {'benefit_id': 'medizinische_rehabilitation'}}
            return result
        return super().__call__(name, arguments, account_id=account_id)


def handler(plan_reply):
    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            return httpx.Response(200, text='data: ' + json.dumps({'choices': [{'index': 0, 'delta': {'content': 'Ok.'},
                'finish_reason': 'stop'}]}) + '\n\ndata: [DONE]\n\n', headers={'Content-Type': 'text/event-stream'})
        name = body.get('response_format', {}).get('json_schema', {}).get('name')
        if name == 'lotse_plan':
            return response({'aktion': 'suche', 'suchfrage': 'Wie beantrage ich eine Reha?', 'rueckfrage': '',
                             'warum': '', 'optionen': [], 'folgefragen': []})
        if name == 'lotse_schritte':
            return plan_reply(body)
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': QUOTE}]})
    return handle


def test_stream_sends_revised_plan_and_stores_it(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    seen = []
    def reply(body):
        seen.append(json.loads(body['messages'][1]['content']))
        return response(proposal(
            {'id': 'leistung:medizinische_rehabilitation', 'kind': 'leistung', 'titel': 'Rehabilitation',
             'status': 'in_progress', 'zusammenfassung': 'Die Reha passt zu Ihrem Anliegen.'},
            {'id': 'antrag:sv_reha_kur_antrag', 'kind': 'antrag', 'titel': 'Reha-Antrag', 'status': 'open'}))
    app = create_app(BenefitExecutor(), azure_transport=httpx.MockTransport(handler(reply)))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Reha beantragen'}).text)
        names = [e['event'] for e in events]
        assert names.index('plan') < names.index('result') and events[-1]['data'] == {'ok': True}
        plan = next(e['data'] for e in events if e['event'] == 'plan')
        assert [s['id'] for s in plan['steps']] == ['leistung:medizinische_rehabilitation', 'antrag:sv_reha_kur_antrag']
        assert plan['steps'][0]['artifacts'] == [] and plan['version'] == 1
        assert [t['id'] for t in seen[0]['vorlagen']][0] == 'leistung:medizinische_rehabilitation'
        assert seen[0]['nachrichten_der_person'] == ['Reha beantragen']
        assert client.get('/api/v1/chat/plan').json() == plan
        # Clearing the demo removes the stored plan with the session.
        client.delete('/api/v1/demo/session', headers=headers)
        assert client.get('/api/v1/chat/plan').status_code == 401


def test_plan_model_failure_falls_back_to_catalogue_and_never_fails_the_turn(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    app = create_app(BenefitExecutor(), azure_transport=httpx.MockTransport(handler(
        lambda body: httpx.Response(200, json={'choices': [{'message': {'content': '{kaputt'}, 'finish_reason': 'stop'}]}))))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Reha beantragen'}).text)
        plan = next(e['data'] for e in events if e['event'] == 'plan')
        assert len(plan['steps']) == 5 and all(s['source'] == 'catalog' for s in plan['steps'])
        assert next(e['data'] for e in events if e['event'] == 'result')['status'] == 'belegt'


def test_no_plan_without_catalogue_reference(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []
    app = create_app(FixtureExecutor(content=QUOTE), azure_transport=httpx.MockTransport(handler(
        lambda body: calls.append(body) or response(proposal()))))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Rehabilitation'}).text)
        assert 'plan' not in [e['event'] for e in events] and calls == []
        assert client.get('/api/v1/chat/plan').json() == {'version': 0, 'steps': []}


def test_benefit_entry_is_quotable_catalogue_evidence_with_documents():
    from backend.agent import evidence_from
    from backend.catalog_evidence import benefit_evidence
    [hit] = evidence_from('get_benefit', {'benefit_id': 'medizinische_rehabilitation'}, REHA)
    assert hit.citation == 'Leistungskatalog: Medizinische Rehabilitation'
    assert 'Benötigte Unterlagen: Aktuelle Befunde in Kopie' in hit.excerpt
    assert 'So beantragen: Beim zuständigen Träger einreichen' in hit.excerpt
    assert 'Voraussetzung: Antrag vor Beginn des Aufenthalts' in hit.excerpt
    assert 'Zuständig: Pensionsversicherungsanstalt (PVA)' in hit.excerpt
    assert hit.read == {'tool': 'get_benefit', 'args': {'benefit_id': 'medizinische_rehabilitation'}}
    assert benefit_evidence({}, {'summary': 'ohne Namen'}) == []
    assert benefit_evidence({}, {'name': 'Nur ein Name'}) == []
    # Whole lines only, within the excerpt budget
    long = {'name': 'X', 'required_documents': ['a' * 3000, 'b' * 3000, 'c' * 10]}
    excerpt = benefit_evidence({}, long)[0].excerpt
    assert 'a' * 3000 in excerpt and 'b' * 3000 not in excerpt


def test_plan_uses_benefits_the_agent_looked_up_even_if_the_answer_cites_another_source(monkeypatch, tmp_path):
    from tests.test_agent import completion, final_answer, tool
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    monkeypatch.setenv('SV_AGENT_ENABLED', 'true')
    rounds = []
    def handle(request):
        body = json.loads(request.content)
        if 'tools' in body:
            rounds.append(body)
            if len(rounds) == 1:
                return completion({'content': None, 'tool_calls': [
                    tool('search_knowledge', {'query': 'Rehabilitation', 'limit': 3}, 1)]}, 'tool_calls')
            if len(rounds) == 2:
                return completion({'content': None, 'tool_calls': [
                    tool('get_benefit', {'benefit_id': 'medizinische_rehabilitation'}, 2)]}, 'tool_calls')
            return completion({'content': 'fertig'}, 'stop')
        name = body.get('response_format', {}).get('json_schema', {}).get('name')
        if name == 'lotse_schritte':
            return httpx.Response(200, json={'choices': [{'message': {'content': '{kaputt'}, 'finish_reason': 'stop'}]})
        if name == 'lotse_plan' or body.get('stream'):
            return handler(None)(request)
        return final_answer(body)
    executor = FixtureExecutor()
    with TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle)), base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Rehabilitation'}).text)
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert result['status'] == 'belegt'
        assert [q['read']['tool'] for q in result['quellen']] == ['read_source_page']
        plan = next(e['data'] for e in events if e['event'] == 'plan')
        assert plan['steps'][0]['id'] == 'leistung:medizinische_rehabilitation'


def test_clarification_becomes_a_step_and_the_next_message_answers_it():
    from backend.plan import add_clarification, answer_clarifications, empty_plan
    plan = add_clarification(empty_plan(), 'Wobei braucht Ihre Mutter am dringendsten Hilfe?')
    [s] = plan['steps']
    assert s['id'] == 'rueckfrage-1' and s['kind'] == 'klaeren' and s['status'] == 'in_progress'
    assert plan['version'] == 1
    answered = answer_clarifications(plan, 'Hilfe zu Hause')
    assert answered['steps'][0]['status'] == 'done'
    assert answered['steps'][0]['summary'] == 'Ihre Antwort: „Hilfe zu Hause“'
    second = add_clarification(answered, 'In welchem Bundesland leben Sie?')
    assert [x['id'] for x in second['steps']] == ['rueckfrage-1', 'rueckfrage-2']
    skipped = answer_clarifications(second, 'Das weiß ich nicht')
    assert [x['status'] for x in skipped['steps']] == ['done', 'skipped']
    # identity data never ends up in a summary
    assert answer_clarifications(add_clarification(empty_plan(), 'Frage?'), '1234567890')['steps'][0]['summary'] == 'Beantwortet.'
    assert answer_clarifications(empty_plan(), 'egal') == empty_plan()


def test_stream_sends_a_plan_for_a_clarification_without_a_plan_model_call(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    names = []
    def handle(request):
        body = json.loads(request.content)
        name = body.get('response_format', {}).get('json_schema', {}).get('name')
        names.append(name)
        if name == 'lotse_plan':
            return response({'aktion': 'rueckfrage', 'suchfrage': 'Hilfe im Alltag',
                             'rueckfrage': 'Wobei braucht Ihre Mutter am dringendsten Hilfe?',
                             'warum': 'Davon hängt der Weg ab.', 'optionen': ['Hilfe zu Hause', 'Pflegegeld'],
                             'folgefragen': []})
        raise AssertionError('no other model call expected')
    app = create_app(FixtureExecutor(), azure_transport=httpx.MockTransport(handle))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Meine Mutter braucht Hilfe im Alltag'}).text)
        names_ = [e['event'] for e in events]
        assert names_.index('plan') < names_.index('result') and events[-1]['data'] == {'ok': True}
        plan = next(e['data'] for e in events if e['event'] == 'plan')
        assert [(s['title'], s['status']) for s in plan['steps']] == [
            ('Wobei braucht Ihre Mutter am dringendsten Hilfe?', 'in_progress')]
        assert names == ['lotse_plan']
        assert client.get('/api/v1/chat/plan').json() == plan
