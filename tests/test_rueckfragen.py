"""Clarifications per topic, topic switches, explicit exclusions and the intent gate of the plan
(QA round 2, plan2 N2/N3/N4/N6)."""
import asyncio
import json

import httpx
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.plan import (CONTEXT, add_clarification, answer_clarifications, apply_exclusions, bundle_question,
    context, declined, empty_plan, excludes, parse_stored, pending_for_planner, resolve_clarification, revise_plan,
    same_clarification, unsure_reply, view, with_context, without_excluded)
from backend.planner import parse_plan
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, start
from tests.test_plan import BenefitExecutor, handler, proposal, templates

BROKEN = httpx.Response(200, json={'choices': [{'message': {'content': '{kaputt'}, 'finish_reason': 'stop'}]})


def planner(**fields):
    base = {'aktion': 'suche', 'suchfrage': 'Wie beantrage ich eine Reha?', 'rueckfrage': '', 'warum': '',
            'optionen': [], 'folgefragen': []}
    return response({**base, **fields})


def asking(question, topic, options=('Hilfe zu Hause', 'Pflegegeld'), **fields):
    return planner(aktion='rueckfrage', rueckfrage=question, warum='Davon hängt der Weg ab.',
                   optionen=list(options), rueckfrage_thema=topic, **fields)


class Model:
    """Stands in for the assistant in revise_plan and counts the plan calls."""
    def __init__(self, reply):
        self.reply, self.calls = reply, []
        self.settings = type('S', (), {'openai_model': 'test'})()

    async def complete(self, body, meter):
        self.calls.append(body)
        if self.reply is None:
            raise ValueError('model unavailable')
        return {'finish_reason': 'stop', 'message': {'content': json.dumps(self.reply)}}


def revise(plan, *, reply=None, procedural, excluded=(), message='Was ist eine Reha?'):
    model = Model(reply)
    revision = asyncio.run(revise_plan(model, plan, templates(), messages=[message], answer='Reha ist …', meter=None,
                                       procedural=procedural, excluded=excluded))
    return revision, model


# --- N2: only the open question, only by a real answer ---------------------------------------------

def test_a_reply_settles_only_the_newest_open_question():
    first = add_clarification(empty_plan(), 'Welchen Punkt brauchen Sie nicht mehr?', 'planschritt')
    both = add_clarification(first, 'In welchem Bundesland wohnt Ihre Mutter?', 'bundesland')
    answered = answer_clarifications(both, 'Steiermark', ['Wien', 'Steiermark'],
                                     asked='In welchem Bundesland wohnt Ihre Mutter?')
    assert [(s['id'], s['status']) for s in answered['steps']] == [
        ('rueckfrage-planschritt', 'in_progress'), ('rueckfrage-bundesland', 'done')]


def test_options_of_another_question_and_free_text_do_not_answer_without_the_planner_decision():
    asked = add_clarification(empty_plan(), 'Welchen Punkt brauchen Sie nicht mehr?', 'planschritt')
    # an appointment option („Hausarzt“) belongs to the appointment question of the last turn
    assert answer_clarifications(asked, 'Hausarzt', ['Hausarzt', 'Facharzt'], asked='Worum geht es bei dem Termin?',
                                 free_text=False) == asked
    assert answer_clarifications(asked, 'Ich brauche nur noch einen Arzttermin.', (),
                                 asked='Welchen Punkt brauchen Sie nicht mehr?', free_text=False) == asked
    # without the planner, a short statement only answers the question the last turn asked
    assert answer_clarifications(asked, 'Den Antrag.', (), asked='Etwas ganz anderes?') == asked
    assert answer_clarifications(asked, 'Den Antrag.', (), asked='Welchen Punkt brauchen Sie nicht mehr?'
                                 )['steps'][0]['status'] == 'done'


def test_topic_switch_leaves_the_question_without_recording_an_answer():
    asked = add_clarification(empty_plan(), 'Welchen Punkt brauchen Sie nicht mehr?', 'planschritt')
    switched = resolve_clarification(asked, 'themenwechsel', 'Ich brauche nur noch einen Arzttermin.')
    [s] = switched['steps']
    assert s['status'] == 'skipped' and 'Arzttermin' not in s['summary'] and 'anderen Anliegen' in s['summary']
    assert resolve_clarification(asked, 'offen', 'Was ist noch offen?') == asked
    # a sentence that answers this very question counts (planner decision), progress included
    done = resolve_clarification(asked, 'beantwortet', 'Den Antrag brauche ich nicht mehr.')
    assert done['steps'][0]['summary'] == 'Ihre Antwort: „Den Antrag brauche ich nicht mehr.“'
    assert context(switched)['unbekannt'] == []


def stream(handle, executor=None):
    client = TestClient(create_app(executor or BenefitExecutor(), azure_transport=httpx.MockTransport(handle)),
                        base_url='https://testserver')
    return client


def test_stream_answered_clarification_then_appointment_does_not_answer_the_old_question(monkeypatch, tmp_path):
    """02-progress T6–T8: „Welchen Punkt brauchen Sie nicht mehr?“ is never answered by „nur noch einen Arzttermin“."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    seen = []
    def handle(request):
        body = json.loads(request.content)
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            data = json.loads(body['messages'][1]['content'])
            seen.append(data)
            if data['nachricht'] == 'Das brauche ich doch nicht.':
                return asking('Welchen Punkt brauchen Sie nicht mehr?', 'planschritt', ('Den Antrag', 'Die Unterlagen'))
            if data['nachricht'] == 'Wie lange dauert das?':
                return planner(offene_rueckfrage='offen')
        return handler(lambda body: BROKEN)(request)
    with stream(handle) as client:
        headers = start(client)
        def turn(text):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            assert events[-1]['data'] == {'ok': True}
            return {s['id']: s for s in client.get('/api/v1/chat/plan').json()['steps']}
        turn('Ich möchte eine Reha beantragen.')
        steps = turn('Das brauche ich doch nicht.')
        assert steps['rueckfrage-planschritt']['status'] == 'in_progress'
        steps = turn('Wie lange dauert das?')  # a side question: the planner keeps the question open
        assert seen[-1]['offene_rueckfrage'] == {'frage': 'Welchen Punkt brauchen Sie nicht mehr?', 'thema': 'planschritt'}
        assert steps['rueckfrage-planschritt']['status'] == 'in_progress'
        steps = turn('Ich brauche nur noch einen Arzttermin.')  # appointment flow, no planner call
        old = steps['rueckfrage-planschritt']
        assert old['status'] == 'skipped' and 'Arzttermin' not in old['summary']


def test_stream_planner_decides_that_a_sentence_answers_the_open_question(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    def handle(request):
        body = json.loads(request.content)
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            message = json.loads(body['messages'][1]['content'])['nachricht']
            if message == 'Das brauche ich doch nicht.':
                return asking('Welchen Punkt brauchen Sie nicht mehr?', 'planschritt', ('Den Antrag', 'Die Unterlagen'))
            if message == 'Den Antrag brauche ich nicht mehr.':
                return planner(offene_rueckfrage='beantwortet')
        return handler(lambda body: BROKEN)(request)
    with stream(handle) as client:
        headers = start(client)
        for text in ('Ich möchte eine Reha beantragen.', 'Das brauche ich doch nicht.', 'Den Antrag brauche ich nicht mehr.'):
            client.post('/api/v1/chat/stream', headers=headers, json={'frage': text})
        steps = {s['id']: s for s in client.get('/api/v1/chat/plan').json()['steps']}
        assert steps['rueckfrage-planschritt']['status'] == 'done'
        assert steps['antrag:sv_reha_kur_antrag']['status'] == 'skipped'


# --- N6: one step per topic, a declined topic is not asked again ------------------------------------

def test_same_topic_in_other_words_reuses_its_step_and_a_declined_topic_is_remembered():
    plan = add_clarification(empty_plan(), 'Wobei braucht Ihre Mutter am dringendsten Hilfe?', 'hilfebedarf')
    unknown = answer_clarifications(plan, 'Das weiß ich nicht', free_text=False)
    assert unknown['steps'][0]['status'] == 'skipped' and declined(unknown, 'hilfebedarf')
    assert not declined(unknown, 'bundesland') and not declined(unknown, 'sonstiges')
    again = add_clarification(unknown, 'Wobei braucht Ihre Mutter die meiste Hilfe?', 'hilfebedarf')
    assert [s['id'] for s in again['steps']] == ['rueckfrage-hilfebedarf']
    assert again['steps'][0]['title'] == 'Wobei braucht Ihre Mutter die meiste Hilfe?'
    assert pending_for_planner(unknown) == (None, [{'thema': 'hilfebedarf', 'status': 'unbekannt'}])
    # a long sentence with „weiß nicht“ is left to the planner
    assert answer_clarifications(plan, 'Ich weiß nicht, wie ich den Antrag stelle, ohne es zu wissen.',
                                 free_text=False) == plan
    # without a topic the step stays numbered
    assert add_clarification(empty_plan(), 'Frage?', 'sonstiges')['steps'][0]['id'] == 'rueckfrage-1'


def test_context_is_stored_but_never_shown():
    plan = with_context({'version': 1, 'steps': []}, {'unbekannt': ['alter'], 'ausschluesse': ['Pflegegeld']})
    stored = parse_stored(json.dumps(plan))
    assert context(stored) == {'unbekannt': ['alter'], 'ausschluesse': ['Pflegegeld']}
    assert CONTEXT not in view(stored)
    assert CONTEXT not in parse_stored(json.dumps({'version': 1, 'steps': [], CONTEXT: 'kaputt'}))
    assert CONTEXT not in with_context(plan, {'unbekannt': [], 'ausschluesse': []})


def test_stream_does_not_ask_a_declined_topic_again(monkeypatch, tmp_path):
    """07-unknown: after „Das weiß ich nicht“, „Wobei braucht Ihre Mutter die meiste Hilfe?“ is not asked."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    seen = []
    def handle(request):
        body = json.loads(request.content)
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            data = json.loads(body['messages'][1]['content'])
            seen.append(data)
            if data['nachricht'].startswith('Meine Mutter'):
                return asking('Wobei braucht Ihre Mutter am dringendsten Hilfe?', 'hilfebedarf')
            if data['nachricht'] == 'Welche Unterstützung gibt es?':
                return asking('Wobei braucht Ihre Mutter die meiste Hilfe?', 'hilfebedarf',
                              suchfrage='Welche Unterstützung gibt es für pflegebedürftige Angehörige?')
        return handler(lambda body: BROKEN)(request)
    with stream(handle) as client:
        headers = start(client)
        def turn(text):
            return parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
        turn('Meine Mutter ist krank und kommt allein nicht mehr zurecht.')
        turn('Das weiß ich nicht')
        events = turn('Welche Unterstützung gibt es?')
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert 'rueckfrage' not in [e['event'] for e in events] and result['status'] == 'belegt'
        assert {'thema': 'hilfebedarf', 'status': 'unbekannt'} in seen[-1]['geklaerte_themen']
        steps = client.get('/api/v1/chat/plan').json()['steps']
        assert [s['id'] for s in steps if s['kind'] == 'klaeren' and s['id'].startswith('rueckfrage')] == [
            'rueckfrage-hilfebedarf']


# --- Clarification loop (v2 N1): never the same question twice, none after „weiß ich nicht“ ---------

HEALTH = 'Geht es Ihnen um Vorsorge, Bewegung oder Ernährung?'
HEALTH_OPTIONS = ('Vorsorge', 'Bewegung', 'Ernährung')


def test_unsure_replies_and_repeated_clarifications_are_recognised():
    for reply in ('Das weiß ich nicht', 'keine Ahnung', 'Egal', 'Bin mir unsicher', "I don't know", 'Не знаю'):
        assert unsure_reply(reply), reply
    for reply in ('Vorsorge', 'Ist es egal, ob ich zuerst den Antrag stelle oder zum Arzt gehe?', 'Wien'):
        assert not unsure_reply(reply), reply
    assert same_clarification('Geht es Ihnen eher um Vorsorge, Bewegung oder Ernährung?', [], HEALTH)
    assert same_clarification('Was ist Ihnen wichtiger?', [*HEALTH_OPTIONS, 'Das weiß ich nicht'], 'Frage?',
                              [*HEALTH_OPTIONS, 'Das weiß ich nicht'])
    assert not same_clarification('In welchem Bundesland wohnen Sie?', ['Wien', 'Tirol'], HEALTH, HEALTH_OPTIONS)


def test_bundle_question_searches_the_request_with_all_offered_answers():
    original = 'Ich möchte etwas für meine Gesundheit tun.'
    options = [*HEALTH_OPTIONS, 'Etwas anderes', 'Das weiß ich nicht']
    assert bundle_question('Das weiß ich nicht', 'Das weiß ich nicht', original, options) == (
        'Ich möchte etwas für meine Gesundheit tun. Welche Angebote gibt es zu Vorsorge, Bewegung und Ernährung?')
    assert bundle_question('Was kann ich für meine Gesundheit tun?', 'Egal', original, options).startswith(
        'Was kann ich für meine Gesundheit tun? Welche Angebote')
    assert bundle_question('Das weiß ich nicht', 'Das weiß ich nicht', original, ['Das weiß ich nicht']) == original


def health_stream(monkeypatch, tmp_path, second):
    """Turn 1 asks HEALTH; the planner answers turn 2 with `second`."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    def handle(request):
        body = json.loads(request.content)
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            message = json.loads(body['messages'][1]['content'])['nachricht']
            if message.startswith('Ich möchte etwas'):
                return asking(HEALTH, 'sonstiges', HEALTH_OPTIONS, suchfrage=message)
            return second(message)
        return handler(lambda body: BROKEN)(request)
    executor = BenefitExecutor()
    client = stream(handle, executor)
    return client, executor


def test_stream_dont_know_never_repeats_the_clarification_and_searches_the_bundle(monkeypatch, tmp_path):
    """v2 N1: „Das weiß ich nicht“ on the health question gave the same question again (loop)."""
    client, executor = health_stream(monkeypatch, tmp_path, lambda message: asking(
        'Geht es Ihnen eher um Vorsorge, Bewegung oder Ernährung?', 'sonstiges', HEALTH_OPTIONS, suchfrage=message))
    with client:
        headers = start(client)
        def turn(text):
            return parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
        first = turn('Ich möchte etwas für meine Gesundheit tun.')
        assert 'rueckfrage' in [e['event'] for e in first]
        calls = len(executor.calls)
        events = turn('Das weiß ich nicht')
        result = next(e['data'] for e in events if e['event'] == 'result')
        assert 'rueckfrage' not in [e['event'] for e in events] and result['status'] == 'belegt'
        queries = [c[1]['query'] for c in executor.calls[calls:] if c[0] == 'search_knowledge']
        assert any('Vorsorge, Bewegung und Ernährung' in q and 'Gesundheit' in q for q in queries), queries


def test_stream_same_clarification_twice_in_a_row_is_not_asked_again(monkeypatch, tmp_path):
    """Whatever the reply, the identical question never comes twice in a row."""
    client, executor = health_stream(monkeypatch, tmp_path, lambda message: asking(
        HEALTH, 'sonstiges', HEALTH_OPTIONS, suchfrage='Welche Gesundheitsangebote gibt es für mich?'))
    with client:
        headers = start(client)
        for text in ('Ich möchte etwas für meine Gesundheit tun.', 'Hm, schwer zu sagen'):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
        assert 'rueckfrage' not in [e['event'] for e in events]
        assert next(e['data'] for e in events if e['event'] == 'result')['status'] == 'belegt'


def test_stream_another_clarification_after_an_answer_is_still_asked(monkeypatch, tmp_path):
    client, _ = health_stream(monkeypatch, tmp_path, lambda message: asking(
        'In welchem Bundesland wohnen Sie?', 'bundesland', ('Wien', 'Tirol'), suchfrage='Bewegungsangebote'))
    with client:
        headers = start(client)
        for text in ('Ich möchte etwas für meine Gesundheit tun.', 'Bewegung'):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
        assert 'rueckfrage' in [e['event'] for e in events]


# --- N3: a definition starts no plan ----------------------------------------------------------------

def test_definition_with_catalogue_templates_starts_no_plan_and_failure_seeds_nothing():
    revision, model = revise(empty_plan(), procedural=False)
    assert revision.plan == empty_plan() and not revision.changed and model.calls == []
    # an existing plan: the model still decides, but its failure adds no templates for a mere definition
    plan = add_clarification(empty_plan(), 'Wobei braucht Ihre Mutter am dringendsten Hilfe?', 'hilfebedarf')
    revision, model = revise(plan, procedural=False)
    assert len(model.calls) == 1 and revision.plan == plan
    # a procedural request with a failed revision keeps the deterministic fallback
    revision, _ = revise(empty_plan(), procedural=True, message='Wie beantrage ich eine Reha?')
    assert revision.plan['steps'][0]['id'] == 'leistung:medizinische_rehabilitation'


def test_stream_definition_question_creates_no_plan_even_if_the_revision_fails(monkeypatch, tmp_path):
    """15-switch-back T1: „Was ist Pflegegeld?“ once got a five-step plan from the fallback merge."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    names = []
    def handle(request):
        body = json.loads(request.content)
        name = body.get('response_format', {}).get('json_schema', {}).get('name')
        names.append(name)
        if name == 'lotse_plan':
            return planner(suchfrage='Was ist eine Reha?', anliegen='information')
        return handler(lambda body: BROKEN)(request)
    with stream(handle) as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Was ist eine Reha?'}).text)
        assert events[-1]['data'] == {'ok': True} and 'plan' not in [e['event'] for e in events]
        assert 'lotse_schritte' not in names
        assert client.get('/api/v1/chat/plan').json()['steps'] == []


def test_planner_intent_counts_as_procedural_request(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    def handle(request):
        body = json.loads(request.content)
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            return planner(suchfrage='Reha für meinen Vater', anliegen='ablauf')
        return handler(lambda body: BROKEN)(request)
    with stream(handle) as client:
        headers = start(client)
        client.post('/api/v1/chat/stream', headers=headers, json={'frage': 'Mein Vater braucht eine Reha.'})
        assert client.get('/api/v1/chat/plan').json()['steps'][0]['id'] == 'leistung:medizinische_rehabilitation'


# --- N4: explicit exclusions ------------------------------------------------------------------------

def test_exclusion_matches_the_benefit_it_names_only():
    assert excludes('Medizinische Hauskrankenpflege', 'medizinische Pflege')
    assert excludes('Medizinische Hauskrankenpflege', 'Hauskrankenpflege')
    assert excludes('Pflegegeld', 'kein Pflegegeld')
    assert not excludes('Pflegegeld', 'medizinische Pflege')
    assert not excludes('Pflegegeld', 'Pflege')
    assert not excludes('Medizinische Rehabilitation', 'medizinische Pflege')
    assert without_excluded(templates(), ['Rehabilitation']) == []
    assert without_excluded(templates(), ['medizinische Pflege']) == templates()


def test_excluded_benefit_gets_no_steps_and_open_steps_are_skipped():
    # the model proposes the excluded benefit anyway: neither its templates nor its ids get in
    reply = proposal({'id': 'leistung:medizinische_rehabilitation', 'kind': 'leistung', 'titel': 'Reha'},
                     {'id': 'neu', 'kind': 'klaeren', 'titel': 'Bundesland nennen'})
    asked = add_clarification(empty_plan(), 'Wobei braucht Ihre Mutter am dringendsten Hilfe?', 'hilfebedarf')
    revision, model = revise(asked, reply=reply, procedural=True, excluded=['Rehabilitation'])
    assert [s['title'] for s in revision.plan['steps']] == ['Bundesland nennen']
    sent = json.loads(model.calls[0]['messages'][1]['content'])
    assert sent['vorlagen'] == [] and sent['von_der_person_ausgeschlossen'] == ['Rehabilitation']
    # the failure fallback adds nothing for it either
    revision, _ = revise(asked, procedural=True, excluded=['Rehabilitation'])
    assert revision.plan == asked
    # an existing case of a benefit ruled out later: its open steps become skipped, done ones stay
    plan = {'version': 1, 'steps': [{**s, 'status': 'done', 'summary': 'x'} if s['kind'] == 'unterlagen' else s
                                    for s in templates()]}
    skipped = apply_exclusions(plan, ['Rehabilitation'])
    assert {s['kind']: s['status'] for s in skipped['steps']}['unterlagen'] == 'done'
    assert {s['status'] for s in skipped['steps'] if s['kind'] != 'unterlagen'} == {'skipped'}


def test_stream_keeps_an_exclusion_for_the_whole_conversation(monkeypatch, tmp_path):
    """06-alltag: „…, aber keine medizinische Pflege“ must not come back as an open case two turns later."""
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    seen, explained, revisions = [], [], []
    def revision(body):
        revisions.append(json.loads(body['messages'][1]['content']))
        return response(proposal({'id': 'leistung:medizinische_rehabilitation', 'kind': 'leistung', 'titel': 'Reha'},
                                 {'id': 'neu', 'kind': 'klaeren', 'titel': 'Bundesland nennen'}))
    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            explained.append(json.loads(body['messages'][1]['content']))
        if body.get('response_format', {}).get('json_schema', {}).get('name') == 'lotse_plan':
            data = json.loads(body['messages'][1]['content'])
            seen.append(data)
            if data['nachricht'].startswith('Meine Mutter'):
                return asking('Wobei braucht Ihre Mutter am dringendsten Hilfe?', 'hilfebedarf',
                              ausschluesse=['Rehabilitation'])
            return planner(offene_rueckfrage='beantwortet', anliegen='ablauf')
        return handler(revision)(request)
    with stream(handle) as client:
        headers = start(client)
        for text in ('Meine Mutter braucht längerfristig Hilfe zu Hause, aber keine Rehabilitation.',
                     'Hilfe im Alltag zu Hause', 'In Graz.'):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            assert events[-1]['data'] == {'ok': True}
        assert seen[-1]['ausschluesse_bisher'] == ['Rehabilitation']
        assert explained and all(e.get('ausgeschlossen') == ['Rehabilitation'] for e in explained)
        assert all(r['vorlagen'] == [] for r in revisions)
        steps = client.get('/api/v1/chat/plan').json()['steps']
        assert not any(s['ref'].get('benefit_id') == 'medizinische_rehabilitation' for s in steps)
        assert 'Reha' not in [s['title'] for s in steps]
        assert all(CONTEXT not in s for s in steps)


# --- planner fields ---------------------------------------------------------------------------------

def test_planner_reads_topic_resolution_exclusions_and_intent():
    content = json.dumps({'aktion': 'rueckfrage', 'suchfrage': 'Pflegegeld?', 'rueckfrage': 'In welchem Bundesland?',
                          'warum': 'Davon hängt die Stelle ab.', 'optionen': ['Wien', 'Tirol'], 'folgefragen': [],
                          'rueckfrage_thema': 'bundesland', 'offene_rueckfrage': 'themenwechsel',
                          'ausschluesse': ['medizinische Pflege', 'medizinische Pflege'], 'anliegen': 'ablauf'})
    plan = parse_plan(content, 'x', True)
    assert (plan.slot, plan.pending, plan.exclusions, plan.intent) == (
        'bundesland', 'themenwechsel', ['medizinische Pflege'], 'ablauf')
    lax = parse_plan(json.dumps({**json.loads(content), 'aktion': 'suche', 'offene_rueckfrage': 'keine',
                                 'anliegen': 'egal'}), 'x', True)
    assert (lax.slot, lax.pending, lax.intent) == ('', '', '')
