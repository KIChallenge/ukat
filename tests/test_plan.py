"""Step plan: catalogue templates, validated model revisions, plan SSE event."""
import json

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.plan import MAX_STEPS, merge, step, templates_for_benefit, validate, view, with_artifacts
from tests.fixtures import EXAMPLES, FixtureExecutor, search_result
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, start

REHA = next(c['output'] for c in EXAMPLES['response_cases'] if c['tool'] == 'get_benefit' and 'error' not in c['output'])
FORM = {'sv_reha_kur_antrag': {'title': 'Antrag auf Rehabilitation'}}
QUOTE = 'Rehabilitation muss im Vorhinein beantragt werden.'


def templates():
    return templates_for_benefit(REHA, FORM)


def proposal(*steps, passend=('medizinische_rehabilitation',), aktiv=''):
    base = {'id': 'neu', 'kind': 'klaeren', 'titel': 'Schritt', 'status': 'open', 'zusammenfassung': '',
            'benefit_id': '', 'form_id': ''}
    return {'schritte': [{**base, **s} for s in steps], 'passende_leistungen': list(passend), 'aktiver_fall': aktiv}


def test_catalogue_templates_follow_the_benefit_entry():
    steps = templates()
    assert [s['id'] for s in steps] == ['leistung:medizinische_rehabilitation', 'klaeren:medizinische_rehabilitation',
        'unterlagen:medizinische_rehabilitation', 'antrag:sv_reha_kur_antrag', 'erledigen:medizinische_rehabilitation',
        'erinnerung:medizinische_rehabilitation']
    assert steps[3]['title'] == 'Antrag: Antrag auf Rehabilitation'
    # Submitting and waiting for the decision are separate steps (N7).
    assert [s['title'] for s in steps[4:]] == ['Antrag einreichen', 'Entscheidung abwarten und Erinnerung setzen']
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
    stored = validate(many, {'version': 0, 'steps': []}, [])
    assert len(stored['steps']) == 12 and len(view(stored)['steps']) == MAX_STEPS
    try:
        validate({'schritte': []}, {'version': 0, 'steps': []}, templates())
        raise AssertionError('empty plan must be rejected')
    except ValueError:
        pass
    merged = merge({'version': 2, 'steps': templates()[:1]}, templates())
    assert merged['version'] == 3 and len(merged['steps']) == 6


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
        assert len(plan['steps']) == 6 and all(s['source'] == 'catalog' for s in plan['steps'])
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
    assert 'Benötigte Unterlage: Aktuelle Befunde in Kopie' in hit.excerpt
    assert 'Zum Antrag: Beim zuständigen Träger einreichen' in hit.excerpt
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


def test_reported_progress_is_recognized_conservatively():
    from backend.plan import reported_progress
    assert reported_progress('Unterlagen hab ich jetzt alle.') == ['gesammelt']
    assert reported_progress('Ich habe den Antrag abgeschickt.') == ['eingereicht']
    assert reported_progress('Ich habe den Antrag ausgefüllt.') == ['ausgefuellt']
    assert reported_progress('Ich habe die Unterlagen eingereicht.') == ['unterlagen_eingereicht']
    assert reported_progress('Den Antrag brauche ich nicht.') == ['antrag_unnoetig']
    for unclear in ('Welche Unterlagen brauche ich?', 'Ich habe noch keinen Antrag ausgefüllt.',
                    'Ich werde den Antrag morgen abschicken.', 'Ich weiß nicht, ob ich alle Unterlagen habe.',
                    'Ich habe alle Unterlagen gelesen.', 'Das brauche ich doch nicht.', 'Abgeschickt', 'Kärnten'):
        assert reported_progress(unclear) == [], unclear


def test_progress_next_to_a_question_counts_but_the_question_does_not():
    from backend.plan import reported_progress
    assert reported_progress('Ich habe den Antrag abgegeben. Wie verfolge ich den Stand weiter?') == ['eingereicht']
    assert reported_progress('Ich habe den Antrag abgegeben, wie verfolge ich den Stand?') == ['eingereicht']
    assert reported_progress('Die Unterlagen habe ich gesammelt. Was ist jetzt noch offen?') == ['gesammelt']
    assert reported_progress('Die Unterlagen habe ich gesammelt und was fehlt noch?') == ['gesammelt']
    assert reported_progress('Was fehlt noch? Den Antrag habe ich abgeschickt.') == ['eingereicht']
    assert reported_progress('Den Antrag habe ich abgeschickt – was ist offen?') == ['eingereicht']
    for unclear in ('Habe ich den Antrag schon abgeschickt?', 'Habe ich den Antrag schon abgeschickt, oder?',
                    'Muss ich die Unterlagen abgeben?', 'Sind alle Unterlagen beisammen, was fehlt noch?',
                    'Ich habe den Antrag nicht abgegeben. Was fehlt?', 'Ich werde den Antrag morgen abgeben. Wo stehe ich?',
                    'Wenn ich den Antrag abgegeben habe, wie geht es weiter?'):
        assert reported_progress(unclear) == [], unclear


def test_apply_progress_updates_only_the_matching_steps_of_one_case():
    from backend.plan import apply_progress
    plan = {'version': 3, 'steps': templates()}
    collected = apply_progress(plan, 'Unterlagen hab ich jetzt alle.')
    status = {s['id']: s['status'] for s in collected['steps']}
    assert status['unterlagen:medizinische_rehabilitation'] == 'done' and collected['version'] == 4
    assert [v for k, v in status.items() if k != 'unterlagen:medizinische_rehabilitation'] == ['open'] * 5
    submitted = apply_progress(collected, 'Ich habe den Antrag abgeschickt.')
    by_id = {s['id']: s for s in submitted['steps']}
    assert by_id['antrag:sv_reha_kur_antrag']['status'] == 'done'
    assert by_id['erledigen:medizinische_rehabilitation']['status'] == 'done'
    assert by_id['erledigen:medizinische_rehabilitation']['summary'] == 'Sie haben den Antrag nach Ihren Angaben eingereicht.'
    # Submitting sets no reminder: waiting for the decision has only started (N7).
    assert by_id['erinnerung:medizinische_rehabilitation']['status'] == 'in_progress'
    assert by_id['erinnerung:medizinische_rehabilitation']['summary'].startswith('Die Entscheidung steht noch aus.')
    assert by_id['klaeren:medizinische_rehabilitation']['status'] == 'open'
    # idempotent; done steps are never reopened or rewritten
    assert apply_progress(submitted, 'Ich habe den Antrag abgeschickt.') is submitted
    assert apply_progress(plan, 'Wie beantrage ich eine Reha?') is plan
    skipped = apply_progress(plan, 'Die Unterlagen brauche ich nicht.')
    assert {s['id']: s['status'] for s in skipped['steps']}['unterlagen:medizinische_rehabilitation'] == 'skipped'


def test_apply_progress_with_two_cases_needs_the_named_benefit():
    from backend.plan import apply_progress, step
    other = [step('leistung:pflegegeld', 'leistung', 'Pflegegeld', benefit_id='pflegegeld'),
             step('antrag:pva_pflegegeld', 'antrag', 'Antrag: Pflegegeld', benefit_id='pflegegeld', form_id='pva_pflegegeld'),
             step('formular-einreichen', 'erledigen', 'Einreichen', form_id='pva_pflegegeld', source='agent')]
    plan = {'version': 1, 'steps': [*templates(), *other]}
    assert apply_progress(plan, 'Ich habe den Antrag abgeschickt.') is plan  # which one? change nothing
    named = apply_progress(plan, 'Ich habe den Pflegegeld-Antrag abgeschickt.')
    changed = [s['id'] for s in named['steps'] if s['status'] == 'done']
    assert changed == ['antrag:pva_pflegegeld', 'formular-einreichen']


def test_progress_is_no_answer_to_an_unrelated_clarification():
    from backend.plan import add_clarification, answer_clarifications, empty_plan
    asked = add_clarification(empty_plan(), 'Von welchem Träger beziehen Sie Ihre Pension?')
    assert answer_clarifications(asked, 'Ich habe den Antrag abgeschickt.') == asked
    assert answer_clarifications(asked, 'Unterlagen hab ich jetzt alle.') == asked
    # a progress text offered as quick reply still answers its question
    options = ['Ja, ich habe alle Unterlagen.']
    assert answer_clarifications(asked, 'Ja, ich habe alle Unterlagen.', options)['steps'][0]['status'] == 'done'


def test_progress_survives_clarification_turns_and_failed_revisions(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    carrier = 'Von welchem Träger beziehen Sie Ihre Pension?'
    def handle(request):
        body = json.loads(request.content)
        name = body.get('response_format', {}).get('json_schema', {}).get('name')
        if name == 'lotse_plan':
            message = json.loads(body['messages'][1]['content'])['nachricht']
            if 'Unterlagen' in message:
                return response({'aktion': 'rueckfrage', 'suchfrage': message, 'rueckfrage': carrier,
                                 'warum': 'Davon hängt die Stelle ab.', 'optionen': ['PVA', 'SVS'], 'folgefragen': []})
        if name == 'lotse_schritte':  # every model revision fails
            return httpx.Response(200, json={'choices': [{'message': {'content': '{kaputt'}, 'finish_reason': 'stop'}]})
        return handler(None)(request)
    with TestClient(create_app(BenefitExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)

        def turn(text):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            assert events[-1]['data'] == {'ok': True}
            return {s['id']: s for s in client.get('/api/v1/chat/plan').json()['steps']}

        steps = turn('Ich möchte eine Reha beantragen.')
        assert {s['status'] for s in steps.values()} == {'open'}
        steps = turn('Unterlagen hab ich jetzt alle.')  # becomes a clarification turn
        assert steps['unterlagen:medizinische_rehabilitation']['status'] == 'done'
        assert steps['rueckfrage-1']['status'] == 'in_progress'
        steps = turn('Ich habe den Antrag abgeschickt.')  # revision fails
        assert steps['antrag:sv_reha_kur_antrag']['status'] == 'done'
        assert steps['erledigen:medizinische_rehabilitation']['status'] == 'done'
        assert steps['unterlagen:medizinische_rehabilitation']['status'] == 'done'
        # the progress report did not answer the carrier question
        assert steps['rueckfrage-1']['status'] == 'in_progress'


def test_status_question_with_reported_progress_answers_from_the_updated_plan(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    with TestClient(create_app(BenefitExecutor(), azure_transport=httpx.MockTransport(handler(None))),
                    base_url='https://testserver') as client:
        headers = start(client)

        def turn(text):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            assert events[-1]['data'] == {'ok': True}
            return next(e['data'] for e in events if e['event'] == 'result')

        turn('Ich möchte eine Reha beantragen.')
        before = client.get('/api/v1/chat/plan').json()
        # a question that only looks like progress changes nothing
        turn('Habe ich den Antrag schon abgeschickt?')
        assert [s['status'] for s in client.get('/api/v1/chat/plan').json()['steps']] == \
            [s['status'] for s in before['steps']]
        answer = turn('Ich habe den Antrag abgegeben. Wie verfolge ich den Stand weiter?')
        steps = {s['id']: s for s in client.get('/api/v1/chat/plan').json()['steps']}
        assert steps['antrag:sv_reha_kur_antrag']['status'] == 'done'
        assert steps['erledigen:medizinische_rehabilitation']['status'] == 'done'
        # the status reply is rendered from the plan after the progress, not from the old one
        assert answer['status'] == 'direkt' and answer['usage']['model_calls'] == 0
        title = steps['antrag:sv_reha_kur_antrag']['title']
        assert f'**{title}** – erledigt' in answer['antwort']
        assert f'**{title}** – offen' not in answer['antwort']

def test_only_procedural_questions_may_start_a_plan_without_catalogue():
    from backend.plan import describes_process
    for question in ('Wie beantrage ich Krankengeld?', 'Welche Unterlagen brauche ich?', 'Wo muss ich mich melden?',
                     'Was muss ich tun, wenn ich krank bin?', 'Wie bekomme ich Wochengeld?', 'Krankmeldung abgeben'):
        assert describes_process(question), question
    for question in ('Was ist Pflegegeld?', 'Wie hoch ist das Krankengeld?', 'Rehabilitation', 'Wer zahlt die Pension?'):
        assert not describes_process(question), question


class PlanModel:
    """Stands in for the assistant in revise_plan: one fixed reply to the plan call."""
    def __init__(self, reply):
        self.reply, self.calls = reply, []
        self.settings = type('S', (), {'openai_model': 'test'})()

    async def complete(self, body, meter):
        self.calls.append(body)
        if isinstance(self.reply, Exception):
            raise self.reply
        return {'finish_reason': 'stop', 'message': {'content': json.dumps(self.reply)}}


def bootstrap(reply, *, answer='Melden Sie sich krank. Ihr Arbeitgeber schickt die Arbeits- und Entgeltbestätigung.',
              evidence='', enabled=True):
    import asyncio
    from backend.plan import empty_plan, revise_plan
    model = PlanModel(reply)
    revision = asyncio.run(revise_plan(model, empty_plan(), [], messages=['Wie beantrage ich Krankengeld?'],
                                       answer=answer, meter=None, bootstrap=enabled, evidence=evidence))
    return revision, model


KRANKENGELD_REPLY = proposal(
    {'kind': 'erledigen', 'titel': 'Krankmeldung abgeben', 'status': 'open', 'benefit_id': 'krankengeld'},
    {'kind': 'unterlagen', 'titel': 'Arbeits- und Entgeltbestätigung', 'status': 'open', 'form_id': 'erfunden'},
    {'kind': 'antrag', 'titel': 'Krankengeld beantragen', 'status': 'open'},
    {'kind': 'klaeren', 'titel': 'Bankverbindung angeben', 'status': 'open', 'zusammenfassung': 'Diagnose: Grippe'})


def test_sourced_procedure_bootstraps_a_plan_without_catalogue_ids():
    revision, model = bootstrap(KRANKENGELD_REPLY)
    steps = revision.plan['steps']
    assert revision.changed and revision.plan['version'] == 1 and len(model.calls) == 1
    assert [s['kind'] for s in steps] == ['erledigen', 'unterlagen', 'antrag', 'klaeren']
    assert all(s['source'] == 'agent' and s['ref'] == {} and s['id'].startswith('agent-') for s in steps)
    assert steps[3]['summary'] == ''
    sent = json.loads(model.calls[0]['messages'][1]['content'])
    assert sent['aktueller_plan'] == [] and sent['vorlagen'] == []
    # Eight steps at most, as for every revision.
    many, _ = bootstrap(proposal(*[{'titel': f'Schritt {i}'} for i in range(12)]))
    from backend.plan import MAX_WORKING, view
    assert len(many.plan['steps']) <= MAX_WORKING and len(view(many.plan)['steps']) == MAX_STEPS


def test_bootstrap_adds_no_application_when_the_source_says_payment_is_automatic():
    revision, _ = bootstrap(KRANKENGELD_REPLY, evidence='Das Krankengeld wird automatisch ausgezahlt.')
    assert 'antrag' not in [s['kind'] for s in revision.plan['steps']] and len(revision.plan['steps']) == 3
    revision, _ = bootstrap(KRANKENGELD_REPLY, answer='Sie müssen keinen gesonderten Antrag stellen.')
    assert 'antrag' not in [s['kind'] for s in revision.plan['steps']]


def test_bootstrap_without_process_or_with_model_failure_keeps_the_plan_empty():
    from backend.plan import empty_plan
    for reply in (proposal(), ValueError('kaputt'), {'falsch': []}):
        revision, _ = bootstrap(reply)
        assert revision.plan == empty_plan() and not revision.changed
    # Without bootstrap there is no model call at all.
    revision, model = bootstrap(KRANKENGELD_REPLY, enabled=False)
    assert revision.plan == empty_plan() and model.calls == []


def test_stream_bootstraps_a_plan_for_a_procedural_question_without_catalogue_entry(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    calls = []
    app = create_app(FixtureExecutor(content=QUOTE), azure_transport=httpx.MockTransport(handler(
        lambda body: calls.append(body) or response(KRANKENGELD_REPLY))))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        # A definition question adds no plan and makes no plan call.
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Was ist Pflegegeld?'}).text)
        assert 'plan' not in [e['event'] for e in events] and calls == []
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers,
                                          json={'frage': 'Wie beantrage ich Krankengeld?'}).text)
        assert next(e['data'] for e in events if e['event'] == 'result')['status'] == 'belegt'
        plan = next(e['data'] for e in events if e['event'] == 'plan')
        assert len(calls) == 1 and [s['title'] for s in plan['steps']][:2] == [
            'Krankmeldung abgeben', 'Arbeits- und Entgeltbestätigung']
        assert all(s['source'] == 'agent' and s['ref'] == {} for s in plan['steps'])
        assert client.get('/api/v1/chat/plan').json() == plan


def test_reply_to_a_clarification_gets_procedure_steps_next_to_the_klaeren_step(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    turns, calls = [], []
    base = handler(lambda body: calls.append(body) or response(KRANKENGELD_REPLY))
    def handle(request):
        body = json.loads(request.content)
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            turns.append(body)
            if len(turns) == 1:
                return response({'aktion': 'rueckfrage', 'suchfrage': '', 'rueckfrage': 'Sind Sie angestellt?',
                                 'warum': 'Das entscheidet die Stelle.', 'optionen': ['Angestellt', 'Selbständig'],
                                 'folgefragen': []})
            return response({'aktion': 'suche', 'suchfrage': 'Wie beantrage ich Krankengeld als Angestellte?',
                             'rueckfrage': '', 'warum': '', 'optionen': [], 'folgefragen': []})
        return base(request)
    app = create_app(FixtureExecutor(content=QUOTE), azure_transport=httpx.MockTransport(handle))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        first = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Ich bekomme kein Gehalt.'}).text)
        assert next(e['data'] for e in first if e['event'] == 'result')['status'] == 'rueckfrage'
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Angestellt'}).text)
        assert len(calls) == 1
        plan = next(e['data'] for e in events if e['event'] == 'plan')
        assert 'Krankmeldung abgeben' in [s['title'] for s in plan['steps']]
        assert json.loads(calls[0]['messages'][1]['content'])['aktueller_plan'][0]['titel'] == 'Sind Sie angestellt?'

HKP = {'benefit_id': 'medizinische_hauskrankenpflege', 'name': 'Medizinische Hauskrankenpflege',
       'required_documents': ['Ärztliche Verordnung'], 'forms': []}
KRANKENGELD = {'benefit_id': 'krankengeld', 'name': 'Krankengeld', 'required_documents': ['Krankmeldung'],
               'forms': []}


def test_benefit_the_answer_rules_out_adds_no_steps():
    """P5: 'Brauche ich dafür Hauskrankenpflege?' – the answer says it covers no household help."""
    offered = templates_for_benefit(HKP, {})
    hkp_steps = [{'id': t['id'], 'kind': t['kind'], 'titel': t['title']} for t in offered]
    empty = {'version': 0, 'steps': []}
    assert validate(proposal(*hkp_steps, passend=()), empty, offered) == empty
    # Next to other steps: the template is rejected and the benefit id cannot be smuggled in.
    plan = {'version': 2, 'steps': [step('rueckfrage-1', 'klaeren', 'Wobei brauchen Sie Hilfe?', status='done',
                                         summary='Einkaufen, Kochen, Putzen.', source='agent')]}
    result = validate(proposal(
        {'id': 'rueckfrage-1', 'kind': 'klaeren', 'titel': 'Wobei brauchen Sie Hilfe?', 'status': 'done',
         'zusammenfassung': 'Einkaufen, Kochen, Putzen.'},
        *hkp_steps,
        {'id': 'neu', 'kind': 'klaeren', 'titel': 'Verordnung klären', 'benefit_id': 'medizinische_hauskrankenpflege'},
        passend=(), aktiv='medizinische_hauskrankenpflege'), plan, offered)
    assert [s['id'] for s in result['steps']] == ['rueckfrage-1', 'agent-1']
    assert result['steps'][1]['ref'] == {} and 'active' not in result
    # A fitting benefit is still taken over.
    taken = validate(proposal(*hkp_steps, passend=('medizinische_hauskrankenpflege',)), empty, offered)
    assert taken['steps'][0]['id'] == 'leistung:medizinische_hauskrankenpflege'
    assert taken['active'] == 'medizinische_hauskrankenpflege'


def brief(steps, **changes):
    return [{'id': s['id'], 'kind': s['kind'], 'titel': s['title'], 'status': changes.get(s['id'], s['status']),
             'zusammenfassung': 'Laut Gespräch erledigt.' if changes.get(s['id']) == 'done' else s['summary']}
            for s in steps]


def test_topic_switch_keeps_the_earlier_case_collapsed_and_returns_to_it():
    """P7: Reha → Krankengeld → 'Zurück zur Reha: Unterlagen hab ich jetzt alle.'"""
    reha = [{**s, 'status': 'done', 'summary': 'Passt.'} if s['kind'] == 'leistung' else s for s in templates()]
    plan = {'version': 3, 'steps': reha, 'active': 'medizinische_rehabilitation'}
    kg = templates_for_benefit(KRANKENGELD, {})
    # The model only returns the new case; the Reha case must not vanish.
    switched = validate(proposal(*brief(kg), passend=('krankengeld',), aktiv='krankengeld'), plan, kg)
    assert switched['active'] == 'krankengeld'
    assert {s['id'] for s in reha} <= {s['id'] for s in switched['steps']}
    shown = view(switched)['steps']
    assert [s['id'] for s in shown] == [s['id'] for s in kg] + ['fall:medizinische_rehabilitation']
    paused = shown[-1]
    assert paused['kind'] == 'leistung' and paused['status'] == 'in_progress'
    assert paused['title'] == 'Medizinische Rehabilitation'
    assert paused['summary'] == 'Pausiert: 1 von 6 Schritten erledigt. Als Nächstes: Zuständige Stelle klären.'
    # Back to Reha: the model updates the Reha documents and leaves Krankengeld out.
    reha_now = [s for s in switched['steps'] if s['ref'].get('benefit_id') == 'medizinische_rehabilitation']
    back = validate(proposal(*brief(reha_now, **{'unterlagen:medizinische_rehabilitation': 'done'}),
                             aktiv='medizinische_rehabilitation'), switched, [])
    assert back['active'] == 'medizinische_rehabilitation'
    by_id = {s['id']: s for s in back['steps']}
    assert by_id['unterlagen:medizinische_rehabilitation']['status'] == 'done'
    assert by_id['leistung:medizinische_rehabilitation']['status'] == 'done'  # progress kept across the switch
    assert {s['id'] for s in kg} <= set(by_id)  # Krankengeld is paused, not deleted
    assert [s['id'] for s in view(back)['steps']][-1] == 'fall:krankengeld'
    assert len(view(back)['steps']) <= MAX_STEPS


def test_active_case_may_drop_its_own_steps_and_old_cases_are_bounded():
    from backend.plan import MAX_CASES
    plan = {'version': 1, 'steps': templates(), 'active': 'medizinische_rehabilitation'}
    # Within the active case the model may still leave out a template that does not apply.
    trimmed = validate(proposal(*brief(templates()[:1]), aktiv='medizinische_rehabilitation'), plan, [])
    assert [s['id'] for s in trimmed['steps']] == ['leistung:medizinische_rehabilitation']
    # More cases than MAX_CASES: the oldest paused case without progress goes, the active one stays.
    steps = [step(f'leistung:b{i}', 'leistung', f'Leistung {i}', benefit_id=f'b{i}') for i in range(MAX_CASES + 1)]
    steps[1] = {**steps[1], 'status': 'in_progress'}
    result = validate(proposal(*brief(steps), passend=(), aktiv='b0'), {'version': 0, 'steps': steps}, [])
    assert [s['id'] for s in result['steps']] == ['leistung:b0', 'leistung:b1', 'leistung:b3', 'leistung:b4']


def test_view_stays_within_budget_and_fallback_seeds_one_benefit():
    kg = templates_for_benefit(KRANKENGELD, {})
    many = [step(f'rueckfrage-{i}', 'klaeren', f'Frage {i}', status='done', summary='Ja.', source='agent')
            for i in range(6)]
    plan = {'version': 1, 'steps': many + templates() + kg, 'active': 'krankengeld'}
    shown = view(plan)['steps']
    assert len(shown) == MAX_STEPS
    # Active case steps first, finished general steps give way, the paused case keeps its line.
    assert [s['id'] for s in shown][-len(kg) - 1:] == [s['id'] for s in kg] + ['fall:medizinische_rehabilitation']
    assert with_artifacts(plan, None)['steps'] == [{**s, 'artifacts': []} for s in shown]
    # Without the model only the first new benefit is seeded, and it becomes the active case.
    merged = merge({'version': 0, 'steps': []}, templates() + kg)
    assert {s['ref'].get('benefit_id') for s in merged['steps']} == {'medizinische_rehabilitation'}
    assert merged['active'] == 'medizinische_rehabilitation'


def test_status_reply_and_form_steps_follow_the_active_case():
    from backend.plan import form_progress, status_reply
    kg = templates_for_benefit(KRANKENGELD, {})
    plan = {'version': 1, 'steps': templates() + kg, 'active': 'krankengeld'}
    text = status_reply(plan, 'Was ist noch offen?')
    assert '**Medizinische Rehabilitation** – offen: Pausiert: 0 von 6 Schritten erledigt.' in text
    # The next action is a step one can act on, not the benefit heading (N7).
    assert text.endswith('Als Nächstes: **Unterlagen sammeln**.')
    # Preparing the Reha form brings the Reha case back.
    form = form_progress(plan, 'angaben', form_id='sv_reha_kur_antrag', title='Antrag auf Rehabilitation')
    assert form['active'] == 'medizinische_rehabilitation'


def test_stream_adds_no_plan_for_a_benefit_the_answer_rules_out(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    def reply(body):
        offered = json.loads(body['messages'][1]['content'])['vorlagen']
        return response(proposal(*[{'id': t['id'], 'kind': t['kind'], 'titel': t['titel']} for t in offered],
                                 passend=()))
    app = create_app(BenefitExecutor(), azure_transport=httpx.MockTransport(handler(reply)))
    with TestClient(app, base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Brauche ich Reha?'}).text)
        assert 'plan' not in [e['event'] for e in events] and events[-1]['data'] == {'ok': True}
        assert client.get('/api/v1/chat/plan').json() == {'version': 0, 'steps': []}


# ---------- Round 2 (report-plan2 N1, N5, N7): cases independent of the catalogue ----------

PFLEGEGELD = {'benefit_id': 'pflegegeld', 'name': 'Pflegegeld', 'required_documents': ['Befunde'],
              'responsible': ['PVA', 'SVS'], 'forms': ['pva_pflegegeld']}
PFLEGEGELD_FORMS = {'pva_pflegegeld': {'title': 'Antrag auf Pflegegeld'}}


def pflegegeld_after_submission():
    """report 02 T1–T7: Pflegegeld collected and submitted, a clarification answered."""
    from backend.plan import apply_progress
    plan = {'version': 1, 'steps': templates_for_benefit(PFLEGEGELD, PFLEGEGELD_FORMS), 'active': 'pflegegeld'}
    plan['steps'][0] = {**plan['steps'][0], 'status': 'in_progress', 'summary': 'Sie möchten Pflegegeld beantragen.'}
    plan['steps'][1] = {**plan['steps'][1], 'status': 'done', 'summary': 'Die PVA ist zuständig.'}
    plan = apply_progress(plan, 'Unterlagen hab ich jetzt alle.')
    plan = apply_progress(plan, 'Ich habe den Antrag abgeschickt.')
    clarification = step('rueckfrage-1', 'klaeren', 'Welchen Punkt brauchen Sie nicht mehr?', status='done',
                         summary='Beantwortet.', source='agent')
    return {**plan, 'steps': [*plan['steps'], clarification]}


def test_submission_does_not_set_the_reminder_and_status_names_an_actionable_step():
    """N7, report 02 T4/T5: 'Ich habe den Antrag abgeschickt.' then 'Was ist noch offen?'."""
    from backend.plan import status_reply
    plan = pflegegeld_after_submission()
    by_id = {s['id']: s for s in plan['steps']}
    assert by_id['antrag:pva_pflegegeld']['status'] == 'done'
    assert by_id['erledigen:pflegegeld']['status'] == 'done'
    assert by_id['erledigen:pflegegeld']['title'] == 'Antrag einreichen'
    reminder = by_id['erinnerung:pflegegeld']
    assert reminder['status'] == 'in_progress' and reminder['kind'] == 'erledigen'
    text = status_reply(plan, 'Was ist noch offen?')
    assert text.endswith('Als Nächstes: **Entscheidung abwarten und Erinnerung setzen**.')
    assert 'Als Nächstes: **Pflegegeld**' not in text
    # Only a benefit heading left: it is named, nothing else is invented.
    only_head = {'version': 1, 'steps': [{**plan['steps'][0]}]}
    assert status_reply(only_head, 'Wo stehe ich?').endswith('Als Nächstes: **Pflegegeld**.')


def test_appointment_after_a_full_plan_is_stored_as_its_own_visible_case():
    """N1, report 02 T8–T10: 'Ich brauche nur noch einen Arzttermin.' → 'Hausarzt in Graz.' → 'Vormittags.'"""
    from tests.test_appointment import new_flow
    from backend.plan import appointment_progress, status_reply
    plan = pflegegeld_after_submission()
    assert len(plan['steps']) + 3 > MAX_STEPS  # the old code stopped adding at MAX_STEPS
    flow = new_flow('Ich brauche nur noch einen Arzttermin.')
    flow['frage'] = 'art'
    asking = appointment_progress(plan, 'fragen', flow)
    assert asking['active'] == 'termin'
    assert [s['id'] for s in asking['steps']][-3:] == ['termin-art', 'termin-ort-zeit', 'termin-vereinbaren']
    shown = view(asking)['steps']
    assert len(shown) <= MAX_STEPS
    assert {'termin-art', 'termin-ort-zeit', 'termin-vereinbaren', 'fall:pflegegeld'} <= {s['id'] for s in shown}
    paused = next(s for s in shown if s['id'] == 'fall:pflegegeld')
    assert paused['status'] == 'in_progress' and paused['summary'].endswith(
        'Als Nächstes: Entscheidung abwarten und Erinnerung setzen.')
    done = new_flow('Termin beim Hausarzt in Graz vormittags')
    final = appointment_progress(asking, 'fertig', done)
    book = next(s for s in view(final)['steps'] if s['id'] == 'termin-vereinbaren')
    assert book['status'] == 'open' and book['title'].startswith('Arzttermin vereinbaren (')
    assert status_reply(final, 'Was ist noch offen?').endswith(f'Als Nächstes: **{book["title"]}**.')
    # Back to Pflegegeld: the model leaves the appointment out; it stays as a collapsed line.
    pg = [s for s in final['steps'] if s['ref'].get('benefit_id') == 'pflegegeld']
    back = validate(proposal(*brief(pg), passend=(), aktiv='pflegegeld'), final, [], 'Zurück zum Pflegegeld.')
    assert back['active'] == 'pflegegeld'
    line = next(s for s in view(back)['steps'] if s['id'] == 'fall:termin')
    assert line['title'] == 'Arzttermin' and line['status'] == 'in_progress'
    assert line['summary'].endswith(f'Als Nächstes: {book["title"]}.')
    # Cancelling the appointment search returns to the previous case.
    cancelled = appointment_progress(asking, 'abgebrochen')
    assert cancelled['active'] == 'pflegegeld'


def test_appointment_is_stored_even_when_every_slot_is_taken():
    from tests.test_appointment import new_flow
    from backend.plan import MAX_CASES, MAX_WORKING, _cases, appointment_progress
    steps = []
    for i in range(MAX_CASES):
        steps += templates_for_benefit({'benefit_id': f'b{i}', 'name': f'Leistung {i}', 'required_documents': ['x'],
                                        'responsible': ['a', 'b'], 'forms': [f'f{i}']}, {})
    plan = {'version': 1, 'steps': steps, 'active': 'b3'}
    assert len(steps) == MAX_WORKING
    result = appointment_progress(plan, 'fragen', {**new_flow('Ich möchte einen Arzttermin'), 'frage': 'art'})
    ids = [s['id'] for s in result['steps']]
    assert 'termin-vereinbaren' in ids and len(ids) <= MAX_WORKING and len(_cases(result['steps'])) <= MAX_CASES
    assert result['active'] == 'termin' and 'leistung:b3' in ids  # the oldest idle case gave way
    assert len(view(result)['steps']) <= MAX_STEPS


def test_catalogue_free_topic_is_its_own_case_and_a_switch_cancels_nothing():
    """N5, report 15: 'Was ist Pflegegeld?' → 'Wie beantrage ich Reha?' → 'Wie beantrage ich Krankengeld?'"""
    pg = templates_for_benefit(PFLEGEGELD, PFLEGEGELD_FORMS)
    plan = {'version': 1, 'steps': pg, 'active': 'pflegegeld'}
    # Switching to Reha: the model marks Pflegegeld as not needed although nobody cancelled it.
    reha = proposal(*brief(templates()), *brief(pg, **{s['id']: 'skipped' for s in pg}), aktiv='medizinische_rehabilitation')
    switched = validate(reha, plan, templates(), 'Wie beantrage ich Reha?')
    assert switched['active'] == 'medizinische_rehabilitation'
    assert {s['status'] for s in switched['steps'] if s['ref'].get('benefit_id') == 'pflegegeld'} == {'open'}
    line = next(s for s in view(switched)['steps'] if s['id'] == 'fall:pflegegeld')
    assert line['status'] == 'open' and line['summary'] != 'Laut Gespräch nicht nötig.'
    # Krankengeld has no catalogue entry: its steps form a case of their own and become active.
    rh = [s for s in switched['steps'] if s['ref'].get('benefit_id') == 'medizinische_rehabilitation']
    kg = proposal(*brief(rh),
                  {'kind': 'leistung', 'titel': 'Krankengeld', 'fall': 'krankengeld'},
                  {'kind': 'klaeren', 'titel': 'Arbeitsunfähigkeit feststellen lassen', 'fall': 'krankengeld'},
                  {'kind': 'antrag', 'titel': 'Antrag stellen', 'fall': 'krankengeld'},
                  {'kind': 'erledigen', 'titel': 'Änderungen melden', 'fall': 'krankengeld'},
                  passend=(), aktiv='krankengeld')
    third = validate(kg, switched, [], 'Wie beantrage ich Krankengeld?')
    assert third['active'] == 'thema:krankengeld'
    new = [s for s in third['steps'] if s['id'].startswith('agent-')]
    assert len(new) == 4 and {s['case'] for s in new} == {'thema:krankengeld'} and all(s['ref'] == {} for s in new)
    shown = view(third)['steps']
    assert [s['id'] for s in shown][:4] == [s['id'] for s in new]
    assert {s['id'] for s in shown[4:]} == {'fall:pflegegeld', 'fall:medizinische_rehabilitation'}
    assert {s['case'] for s in shown[:4]} == {'thema:krankengeld'}
    # Without fall the model's new heading still starts its own topic; the following steps join it.
    unnamed = proposal(*brief(rh), {'kind': 'leistung', 'titel': 'Krankengeld'}, {'kind': 'unterlagen', 'titel': 'Krankmeldung'})
    fourth = validate(unnamed, switched, [], 'Wie beantrage ich Krankengeld?')
    assert fourth['active'] == 'thema:krankengeld'
    assert [s.get('case') for s in fourth['steps'] if s['id'].startswith('agent-')] == ['thema:krankengeld'] * 2
    # Back to Reha: the paused Krankengeld case keeps its steps and its line, with a stable key.
    back = validate(proposal(*brief(rh), passend=(), aktiv='medizinische_rehabilitation'), third, [], 'Zurück zur Reha.')
    assert {s['id'] for s in new} <= {s['id'] for s in back['steps']}
    assert 'fall:thema:krankengeld' in [s['id'] for s in view(back)['steps']]
    # An explicit cancellation may mark a case as not needed.
    gone = validate(proposal(*brief(rh, **{s['id']: 'skipped' for s in rh}), passend=(), aktiv='thema:krankengeld'),
                    back, [], 'Die Reha brauche ich nicht mehr.')
    assert {s['status'] for s in gone['steps'] if s['ref'].get('benefit_id') == 'medizinische_rehabilitation'} == {'skipped'}


def test_bootstrapped_plan_is_a_topic_case():
    revision, _ = bootstrap(KRANKENGELD_REPLY)
    assert {s.get('case') for s in revision.plan['steps']} == {'thema:krankmeldung_abgeben'}
    assert revision.plan['active'] == 'thema:krankmeldung_abgeben'


def test_paused_cases_share_a_line_instead_of_disappearing():
    from backend.plan import MAX_CASES
    active = [step(f'agent-{i}', 'klaeren', f'Schritt {i}', source='agent') for i in range(6)]
    for s in active:
        s['case'] = 'thema:a'
    general = [step('rueckfrage-1', 'klaeren', 'Offene Frage', status='in_progress', source='agent')]
    paused = []
    for i in range(MAX_CASES - 1):
        paused += [step(f'leistung:p{i}', 'leistung', f'Fall {i}', benefit_id=f'p{i}')]
    plan = {'version': 1, 'steps': paused + general + active, 'active': 'thema:a'}
    shown = view(plan)['steps']
    assert len(shown) == MAX_STEPS
    more = shown[-1]
    assert more['id'] == 'fall:weitere' and more['kind'] == 'leistung'
    assert all(f'Fall {i}' in more['title'] for i in range(MAX_CASES - 1))
    assert 'rueckfrage-1' in [s['id'] for s in shown]


def test_cited_form_without_benefit_joins_the_topic_of_the_answer():
    """Live check: 'Wie beantrage ich Reha?' cited only the form; the model's own steps are topic 'reha'."""
    form = [step('antrag:sv_reha_kur_antrag', 'antrag', 'Antrag: Antrag auf Rehabilitation', form_id='sv_reha_kur_antrag')]
    reply = proposal({'kind': 'klaeren', 'titel': 'Zuständige Stelle', 'fall': 'reha'},
                     {'id': 'antrag:sv_reha_kur_antrag', 'kind': 'antrag', 'titel': 'Antrag ausfüllen', 'fall': ''},
                     {'kind': 'erledigen', 'titel': 'Antrag einreichen', 'fall': 'reha'}, passend=(), aktiv='reha')
    plan = validate(reply, {'version': 0, 'steps': []}, form, 'Wie beantrage ich Reha?')
    assert {s['case'] for s in view(plan)['steps']} == {'thema:reha'}
    assert plan['active'] == 'thema:reha' and not any(s['id'].startswith('fall:') for s in view(plan)['steps'])
