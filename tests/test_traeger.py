"""The person's carrier (SVS, BVAEB, ÖGK) and notes when a cited rule belongs to another carrier."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agent import PublicAgent
from backend.main import create_app
from backend.models import AnswerClaim, AnswerResponse, AnswerSource
from backend.traeger import Carrier, carrier_note, explanation_note, explanation_rule, foreign_carriers, person_carrier
from tests.fixtures import FixtureExecutor
from tests.test_agent import completion, tool
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start


@pytest.mark.parametrize('message,expected', [
    ('Ich bin selbständig und bei der SVS versichert.', Carrier('svs', True)),
    ('Bekomme ich als Selbständiger Krankengeld?', Carrier('svs', False)),
    ('Ich bin Landwirtin.', Carrier('svs', False)),
    ('Ich bin 72 und bei der BVAEB versichert.', Carrier('bvaeb', True)),
    ('Ich bin Beamtin im Ruhestand.', Carrier('bvaeb', False)),
    ('Ich bekomme eine Pension von der PVA.', Carrier('oegk', False, 'pva')),
    ('Meine Kasse ist die Österreichische Gesundheitskasse.', Carrier('oegk', True)),
    ('Ich bin nicht bei der ÖGK, sondern bei der SVS.', Carrier('svs', True)),
    ('Ich bin nicht mehr selbständig.', None),
    ('Zahlt die ÖGK oder die SVS?', None),        # the person did not say which one is theirs
    ('Wie beantrage ich bei der PVA Pflegegeld?', None),  # a pension insurer, not the health insurer
    ('Wer ist für eine Reha zuständig?', None),
])
def test_carrier_from_the_message(message, expected):
    assert person_carrier(message) == expected


def test_carrier_from_history_then_memory_and_latest_wins():
    history = ['Ich bin bei der ÖGK versichert.', 'Ich bin jetzt selbständig und bei der SVS.']
    assert person_carrier('Wer ist für meine Reha zuständig?', history) == Carrier('svs', True)
    assert person_carrier('Wer zahlt die Fahrt?', ['Rollator?'], ['Ist bei der BVAEB versichert']) == Carrier('bvaeb', True)
    # The current message overrides the history and memory.
    assert person_carrier('Ich bin bei der BVAEB.', history, ['Ist bei der SVS versichert']).id == 'bvaeb'


def answer(beleg, citation='Leistungskatalog: Medizinische Rehabilitation', title='Medizinische Rehabilitation'):
    return AnswerResponse(status='belegt', antwort='In den Unterlagen steht: …',
        quellen=[AnswerSource(id='Q1', title=title, excerpt=beleg, citation=citation, read={})],
        aussagen=[AnswerClaim(text=beleg, quellen_id='Q1', beleg=beleg)])


REHA = ('Zuständig: Österreichische Gesundheitskasse (ÖGK) – Medizinische Rehabilitation aus der '
        'Krankenversicherung (§ 154a ASVG); die ÖGK prüft und bewilligt den Antrag.')
FAHRT = ('Die ÖGK ersetzt Fahrtkosten zu Ärztin oder Arzt, Krankenhaus, Rehabilitation und weiteren Behandlungen')


def test_svs_person_gets_no_oegk_reha_rule_as_theirs():  # u10
    note = carrier_note(answer(REHA), Carrier('svs', True))
    assert 'stammt von der ÖGK' in note and 'bei der SVS versichert' in note and 'in der Regel die SVS' in note
    assert 'Zuständig ist' not in note


def test_bvaeb_person_gets_no_oegk_travel_costs_as_theirs():  # u11
    note = carrier_note(answer(FAHRT, 'Leistungskatalog: Zuschuss zu Fahrtkosten (Reisekosten)'), Carrier('bvaeb', False))
    assert 'stammt von der ÖGK' in note and 'in der Regel bei der BVAEB' in note


def test_known_carrier_also_checks_the_citation_of_an_oegk_rule():
    rule = answer('Kosten für eine Begleitperson werden für Kinder unter 15 Jahren ersetzt.',
                  '§ 46 Abs. 3 Satzung ÖGK 2025', 'Satzung ÖGK 2025')
    assert foreign_carriers(rule, Carrier('svs', True)) == ['oegk']
    # Unknown carrier: only a carrier named in the quote itself counts.
    assert carrier_note(rule, None) is None


def test_own_carrier_and_neutral_rules_get_no_note():
    svs_rule = answer('ab dem 43. Tag der Arbeitsunfähigkeit Anspruch auf eine Unterstützungsleistung der SVS',
                      '§ 104a GSVG', 'GSVG')
    assert carrier_note(svs_rule, Carrier('svs', True)) is None
    assert carrier_note(answer(REHA), Carrier('oegk', True)) is None
    assert carrier_note(answer('Der Pflegebedarf dauert voraussichtlich mindestens sechs Monate.', '§ 4 BPGG', 'BPGG'),
                        Carrier('bvaeb', True)) is None
    assert carrier_note(AnswerResponse(status='nicht_belegt', antwort='x', quellen=[], aussagen=[]),
                        Carrier('svs', True)) is None


def test_unknown_carrier_keeps_an_oegk_rule_general():
    note = carrier_note(answer(FAHRT), None)
    assert 'gilt für ÖGK-Versicherte' in note and 'SVS' in note and 'BVAEB' in note


def test_explanation_note_only_when_a_rule_is_another_carriers():
    unknown = explanation_note(answer(FAHRT), None)
    assert 'Regel von der ÖGK' in unknown and 'SVS, der BVAEB oder einer Krankenfürsorgeanstalt' in unknown
    assert 'genau einmal' in unknown and 'Versicherte der ÖGK' in unknown
    assert 'direkt bei der SVS' in explanation_note(answer(REHA), Carrier('svs', True))
    assert explanation_note(answer(REHA), Carrier('oegk', True)) == ''
    assert explanation_note(AnswerResponse(status='nicht_belegt', antwort='x', quellen=[], aussagen=[]), None) == ''


def test_pension_insurer_rule_is_foreign_for_svs_but_not_for_oegk():
    pva = answer('Zuständig: Pensionsversicherungsanstalt (PVA) – Rehabilitation aus der Pensionsversicherung')
    assert foreign_carriers(pva, Carrier('svs', True)) == ['pva']
    assert foreign_carriers(pva, Carrier('oegk', False)) == []


def test_explanation_rule_names_the_person_carrier():
    assert 'bei der SVS versichert' in explanation_rule(Carrier('svs', True))
    assert 'vermutlich bei der BVAEB' in explanation_rule(Carrier('bvaeb', False))
    assert 'unbekannt' in explanation_rule(None)


def test_pva_pension_and_health_insurer_stay_separate_roles():  # r2 c11-01/c11-02
    carrier = person_carrier('Ich bin Pensionistin und bekomme meine Pension von der PVA. Wer bezahlt meine Reha?')
    assert carrier == Carrier('oegk', False, 'pva')
    rule = explanation_rule(carrier)
    assert 'Pension der PVA' in rule and 'Pensionsversicherungsträger, nicht ihre Krankenversicherung' in rule
    assert 'in der Regel bei der ÖGK' in rule and 'nie „als ÖGK-Versicherte“' in rule
    # Responsibility per benefit, only when a quote says so; no flat „für die Person ist die ÖGK zuständig“.
    assert 'hängt von der Leistung' in rule and 'nie pauschal „für Sie ist … zuständig“' in rule
    assert 'für die Person die ÖGK zuständig' not in rule
    # A PVA statute (Fahrtkosten bei Reha) is not „a rule of another carrier“ for her.
    assert 'PVA' not in rule.split('Stammt ein Zitat von')[1].split(',')[0]
    pva = answer('Reise– oder Transportkosten werden von der Anstalt übernommen.',
                 '§ 5 Satzung PVA', 'Satzung 2020 der Pensionsversicherungsanstalt')
    assert carrier_note(pva, carrier) is None


def test_own_pension_insurer_is_not_foreign_for_another_health_insurer():
    pva = answer('Zuständig: Pensionsversicherungsanstalt (PVA) – Rehabilitation aus der Pensionsversicherung')
    assert foreign_carriers(pva, Carrier('bvaeb', True, 'pva')) == []
    assert foreign_carriers(pva, Carrier('bvaeb', True)) == ['pva']


def test_note_for_pension_inferred_carrier_keeps_the_uncertainty():
    note = carrier_note(answer('Die SVS ersetzt Fahrtkosten.'), Carrier('oegk', False, 'pva'))
    assert 'Pension der PVA' in note and 'in der Regel bei der ÖGK' in note and 'Zuständigkeit' in note


def test_conditional_rule_is_not_applied_to_the_person():  # r2 c12-01 (Bundesbeamtin, Krankengeld)
    for carrier in (Carrier('bvaeb', True), Carrier('oegk', False, 'pva'), None):
        rule = explanation_rule(carrier)
        assert 'nie mit „Für Sie gilt“' in rule and 'ausgenommen' in rule


def test_agent_filters_unfiltered_searches_by_the_person_carrier():
    assert PublicAgent._with_insurer('search_knowledge', {'query': 'Reha'}, 'svs') == {'query': 'Reha', 'insurer': 'svs'}
    assert PublicAgent._with_insurer('list_benefits', {}, 'bvaeb') == {'insurer': 'bvaeb'}
    # An explicit filter of the planner and other tools stay unchanged.
    assert PublicAgent._with_insurer('search_knowledge', {'query': 'x', 'insurer': 'oegk'}, 'svs')['insurer'] == 'oegk'
    assert PublicAgent._with_insurer('get_benefit', {'benefit_id': 'x'}, 'svs') == {'benefit_id': 'x'}
    assert PublicAgent._with_insurer('search_knowledge', {'query': 'x'}, None) == {'query': 'x'}


def test_rest_agent_searches_with_insurer_and_adds_the_note(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setenv('SV_AGENT_ENABLED', 'true')
    executor = FixtureExecutor(content=FAHRT + '.')
    plans = []

    def handle(request):
        body = json.loads(request.content)
        if 'tools' not in body:
            source = json.loads(body['messages'][1]['content'])['quellen'][0]
            return completion({'content': json.dumps({'weiss_ich_nicht': False, 'aussagen': [
                {'text': 'x', 'quellen_id': source['id'], 'beleg': FAHRT}]})})
        plans.append(body)
        assert 'bei der BVAEB versichert' in body['messages'][0]['content']
        if len(plans) == 1:
            return completion({'content': None, 'tool_calls': [tool('search_knowledge', {'query': 'Fahrtkosten'})]},
                              'tool_calls')
        return completion({'content': 'fertig'})

    with TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle))) as client:
        body = client.post('/api/v1/frage', json={'frage': 'Ich bin bei der BVAEB versichert. Bekomme ich Fahrtkosten ersetzt?'}).json()
    assert [args.get('insurer') for name, args, _ in executor.calls if name == 'search_knowledge'] == ['bvaeb']
    assert body['status'] == 'belegt' and 'Ansprechstelle ist in der Regel die BVAEB' in body['wegweiser']


def test_demo_chat_uses_the_carrier_from_history_for_search_note_and_explanation(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    explanations = []

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            explanations.append(body['messages'][0]['content'])
            chunks = [{'choices': [{'index': 0, 'delta': {'content': 'Antwort [Q1].'}, 'finish_reason': 'stop'}]},
                      {'choices': [], 'usage': {'total_tokens': 5}}]
            return httpx.Response(200, text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n',
                                  headers={'Content-Type': 'text/event-stream'})
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            question = json.loads(body['messages'][1]['content'])['nachricht']
            return response(plan('suche', suchfrage=question, folgefragen=['Welche Unterlagen?']))
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return response({'weiss_ich_nicht': False, 'aussagen': [{'text': 'x', 'quellen_id': 'Q1', 'beleg': REHA}]})

    executor = FixtureExecutor(content=REHA)
    with TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)

        def turn(text):
            events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': text}).text)
            return next(e['data'] for e in events if e['event'] == 'result')

        first = turn('Ich bin selbständig und bei der SVS versichert. Was steht mir nach dem Spital zu?')
        second = turn('Wer ist bei mir für eine Reha zuständig?')
    # No fixed note above the answer: the explanation says it once, in its own words.
    assert all(t['wegweiser'] is None for t in (first, second))
    assert all('nicht maßgeblich' in e and 'direkt bei der SVS' in e for e in explanations)
    assert [args.get('insurer') for name, args, _ in executor.calls if name == 'search_knowledge'] == ['svs', 'svs']
    assert all('bei der SVS versichert' in e for e in explanations) and len(explanations) == 2
