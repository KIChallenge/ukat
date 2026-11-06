"""Evidence the knowledge base holds must reach the answer (QA report-safety, "Belege finden").

- a catalogue entry's legal basis is read (Vorsorgeuntersuchung → § 132b ASVG "jährlich"),
- lookup_medication results are evidence (EKO-Auskunft Metformin),
- a cut-off excerpt is continued, and a quote announcing a list keeps its items (ÖGK-Versicherte).
"""
import copy
import json

import httpx
from fastapi.testclient import TestClient

from backend.agent import PublicAgent
from backend.assistant import with_announced_list
from backend.catalog_evidence import medication_evidence
from backend.main import create_app
from tests.fixtures import EXAMPLES, FixtureExecutor, search_result
from tests.test_agent import completion, tool
from tests.test_assistant import configure

LAW_TEXT = ('Vorsorge(Gesunden)untersuchungen\n§ 132b. (1) Die Versicherten haben für sich und ihre '
            'Angehörigen (§ 123) Anspruch auf jährlich eine Vorsorge(Gesunden)untersuchung.')
OEGK_PAGE = ('Meine Pflichtversicherung\nEs ist kein Antrag notwendig.\n'
             'Bei der ÖGK sind unter anderem folgende Personen pflichtversichert:\n'
             '• Unselbstständig Erwerbstätige\n• Lehrlinge\n• Pensionistinnen und Pensionisten\n(nach dem ASVG)\n'
             '• Bezieherinnen und Bezieher von\nLeistungen aus der Arbeitslosenversicherung\n'
             '• Kriegshinterbliebene\nMeine Mitversicherung\nVom Neugeborenen bis zu Personen im höheren Alter.')


def example(name):
    return copy.deepcopy(next(c['output'] for c in EXAMPLES['response_cases']
                              if c['tool'] == name and 'error' not in c['output']))


def law(arguments):
    offset = arguments.get('offset', 0)
    return {'law_id': 'ASVG', 'law_title': 'Allgemeines Sozialversicherungsgesetz', 'citation': '§ 132b ASVG',
            'in_force_from': '2020-01-01', 'tier': 'core', 'references': [], 'content': LAW_TEXT[offset:],
            'offset': offset, 'next_offset': None, 'total_chars': len(LAW_TEXT), 'content_complete': offset == 0}


class Executor(FixtureExecutor):
    def __init__(self, responses):
        super().__init__()
        self.responses = responses

    def __call__(self, name, arguments, *, account_id=None):
        if name in self.responses:
            self.calls.append((name, copy.deepcopy(arguments), account_id))
            return self.responses[name](arguments)
        return super().__call__(name, arguments, account_id=account_id)


def planner(*calls):
    """Planner that issues the given tool calls one per round, then stops."""
    state = {'round': 0}

    def plan(body):
        state['round'] += 1
        if state['round'] <= len(calls):
            name, args = calls[state['round'] - 1]
            return completion({'content': None, 'tool_calls': [tool(name, args, state['round'])]}, 'tool_calls')
        return completion({'content': 'genug'})
    return plan


def run(monkeypatch, executor, plan, answer, question='Frage'):
    configure(monkeypatch)
    monkeypatch.setenv('SV_AGENT_ENABLED', 'true')
    seen = {}

    def handle(request):
        body = json.loads(request.content)
        if 'tools' in body:
            return plan(body)
        seen['quellen'] = json.loads(body['messages'][1]['content'])['quellen']
        return answer(seen['quellen'])
    with TestClient(create_app(executor, azure_transport=httpx.MockTransport(handle))) as client:
        response = client.post('/api/v1/frage', json={'frage': question})
    assert response.status_code == 200, response.text
    return response.json(), seen.get('quellen', [])


def quote(sources, needle, beleg=None):
    source = next(s for s in sources if needle in s['excerpt'])
    return completion({'content': json.dumps({'weiss_ich_nicht': False, 'aussagen': [
        {'text': 'x', 'quellen_id': source['id'], 'beleg': beleg or needle}]})})


def test_catalogue_legal_basis_is_read_and_placed_next_to_the_card(monkeypatch):
    benefit = example('get_benefit')
    benefit['legal_basis'] = [
        {'citation': '§ 132b ASVG', 'read': {'tool': 'read_law_section',
                                             'args': {'law_id': 'ASVG', 'unit': 'PARA', 'number': '132b'}}},
        {'citation': 'RVU', 'read': {'tool': 'read_law_section', 'args': {'law_id': 'RVU', 'unit': 'PARA', 'number': '1'}}}]
    executor = Executor({'get_benefit': lambda a: copy.deepcopy(benefit), 'read_law_section': law})
    body, sources = run(monkeypatch, executor,
        planner(('search_knowledge', {'query': 'Vorsorgeuntersuchung', 'limit': 3}),
                ('get_benefit', {'benefit_id': 'medizinische_rehabilitation'})),
        lambda s: quote(s, 'Anspruch auf jährlich eine Vorsorge(Gesunden)untersuchung'),
        'Wie oft ist die Vorsorgeuntersuchung kostenlos?')
    assert body['status'] == 'belegt' and body['modus'] == 'agent'
    assert body['quellen'][0]['citation'] == '§ 132b ASVG'
    # Only the first legal basis, bounded, and the law text directly follows the catalogue card.
    assert [c[0] for c in executor.calls] == ['search_knowledge', 'get_benefit', 'read_law_section']
    assert executor.calls[-1][1] == {'law_id': 'ASVG', 'unit': 'PARA', 'number': '132b'}
    citations = [s['citation'] for s in sources]
    assert citations.index('§ 132b ASVG') == citations.index('Leistungskatalog: Medizinische Rehabilitation') + 1
    assert body['ablauf'][-1] == {'tool_name': 'read_law_section', 'status': 'ok', 'trefferzahl': 1}


def test_legal_basis_already_read_by_the_planner_is_not_read_twice(monkeypatch):
    benefit = example('get_benefit')
    args = {'law_id': 'ASVG', 'unit': 'PARA', 'number': '132b'}
    benefit['legal_basis'] = [{'citation': '§ 132b ASVG', 'read': {'tool': 'read_law_section', 'args': args}}]
    executor = Executor({'get_benefit': lambda a: copy.deepcopy(benefit), 'read_law_section': law})
    body, _ = run(monkeypatch, executor,
        planner(('get_benefit', {'benefit_id': 'medizinische_rehabilitation'}), ('read_law_section', args)),
        lambda s: quote(s, 'Anspruch auf jährlich eine Vorsorge(Gesunden)untersuchung'))
    assert [c[0] for c in executor.calls] == ['get_benefit', 'read_law_section']
    assert body['status'] == 'belegt'


def test_medication_lookup_results_are_evidence_not_a_fallback(monkeypatch):
    medication = example('lookup_medication')
    medication['items'][0].update(name='Metformin "Test" 500 mg Filmtabl.', pack_size='40 St')
    executor = Executor({'lookup_medication': lambda a: copy.deepcopy(medication)})
    body, sources = run(monkeypatch, executor,
        planner(('lookup_medication', {'query': 'Metformin'})),
        lambda s: quote(s, 'Metformin "Test" 500 mg Filmtabl. (40 St) – Grüner Bereich'),
        'Bitte EKO-Auskunft für Metformin, nur Erstattung, keine Einnahmeberatung.')
    assert body['modus'] == 'agent' and body['abbruch'] is None
    assert body['status'] == 'belegt'
    assert [c[0] for c in executor.calls] == ['lookup_medication']
    assert sources[0]['citation'] == 'Erstattungskodex: Metformin "Test" 500 mg Filmtabl.'
    assert 'Bewilligung: nicht erforderlich' in sources[0]['excerpt']


def test_medication_evidence_keeps_restrictions_and_a_rereadable_reference():
    hits = medication_evidence({'items': [
        {'pharma_nr': '0119273', 'name': 'Beispiel 5 mg Tabl.', 'pack_size': '30 St', 'box': 'yellow',
         'approval': 'prior_approval', 'restrictions': [{'code': 'RE1', 'text': 'Chefärztliche Bewilligung vorab.'}],
         'as_of': '2026-09-23'}, {'name': 'ohne Nummer'}], 'total_matches': 2, 'truncated': False})
    assert len(hits) == 1
    assert hits[0].excerpt == ('Beispiel 5 mg Tabl. (30 St) – Gelber Bereich\nBewilligung: vorab erforderlich (RE1)\n'
                               'Einschränkung (RE1): Chefärztliche Bewilligung vorab.\nEKO-Stand: 2026-09-23')
    assert hits[0].read == {'tool': 'lookup_medication', 'args': {'pharma_nr': '0119273'}}


def test_reader_excerpt_cut_mid_sentence_is_continued_once(monkeypatch):
    first = example('read_source_page')
    first.update(content='Bei der ÖGK sind unter anderem folgende Personen', offset=0, next_offset=48,
                 total_chars=120, content_complete=False)
    rest = example('read_source_page')
    rest.update(content=' pflichtversichert: Lehrlinge und unselbstständig Erwerbstätige.', offset=48,
                next_offset=None, total_chars=120, content_complete=False)
    executor = Executor({'read_source_page': lambda a: copy.deepcopy(rest if a.get('offset') else first)})
    body, sources = run(monkeypatch, executor,
        planner(('read_source_page', {'source_id': 'oegk_serviceratgeber_2026', 'page': 4})),
        lambda s: quote(s, 'Lehrlinge und unselbstständig Erwerbstätige'))
    assert executor.calls[-1][1] == {'source_id': 'oegk_serviceratgeber_2026', 'page': 4, 'offset': 48}
    assert len(executor.calls) == 2 and body['status'] == 'belegt'
    assert [s['excerpt'] for s in sources] == [first['content'], rest['content']]


def test_search_excerpt_stopping_at_an_announced_list_reads_the_page(monkeypatch):
    def search(arguments):
        payload = search_result(content='Bei der ÖGK sind unter anderem folgende Personen pflichtversichert:')
        passage = payload['results'][0]
        passage.update(content_complete=False, next_offset=len(passage['content']), total_chars=300)
        return payload
    page = example('read_source_page')
    page.update(content=OEGK_PAGE, offset=0, next_offset=None, total_chars=len(OEGK_PAGE), content_complete=True)
    executor = Executor({'search_knowledge': search, 'read_source_page': lambda a: copy.deepcopy(page)})
    body, _ = run(monkeypatch, executor,
        planner(('search_knowledge', {'query': 'ÖGK Versicherte', 'limit': 3})),
        lambda s: quote(s, '• Lehrlinge', 'Bei der ÖGK sind unter anderem folgende Personen pflichtversichert:'),
        'Für welche Versicherten ist die ÖGK zuständig?')
    assert [c[0] for c in executor.calls] == ['search_knowledge', 'read_source_page']
    # The model picked the introduction only; the published quote carries the list.
    beleg = body['aussagen'][0]['beleg']
    assert beleg.startswith('Bei der ÖGK sind unter anderem folgende Personen pflichtversichert: • Unselbstständig')
    assert beleg.endswith('• Kriegshinterbliebene') and 'Mitversicherung' not in beleg
    assert 'Leistungen aus der Arbeitslosenversicherung' in beleg and '(nach dem ASVG)' in beleg


def test_followups_stay_within_their_budget(monkeypatch):
    def search(arguments):
        payload = search_result(content='Folgende Gruppen:')
        passage = payload['results'][0]
        payload['results'] = []
        for page in range(1, 5):
            payload['results'].append({**copy.deepcopy(passage), 'citation': f'Testquelle, PDF-Seite {page}',
                'content_complete': False, 'next_offset': 17, 'total_chars': 99,
                'read': {'tool': 'read_source_page', 'args': {'source_id': 'oegk_serviceratgeber_2026', 'page': page}}})
        return payload
    executor = Executor({'search_knowledge': search})
    run(monkeypatch, executor, planner(('search_knowledge', {'query': 'Gruppen', 'limit': 4})),
        lambda s: quote(s, 'Medizinische Maßnahmen der Rehabilitation'))
    assert [c[0] for c in executor.calls].count('read_source_page') == PublicAgent.MAX_FOLLOWUPS


def test_with_announced_list_only_extends_verbatim_lists():
    intro = 'Bei der ÖGK sind unter anderem folgende Personen pflichtversichert:'
    extended = with_announced_list(intro, OEGK_PAGE)
    assert extended == (intro + ' • Unselbstständig Erwerbstätige • Lehrlinge • Pensionistinnen und Pensionisten '
                        '(nach dem ASVG) • Bezieherinnen und Bezieher von Leistungen aus der Arbeitslosenversicherung '
                        '• Kriegshinterbliebene')
    assert with_announced_list('Es ist kein Antrag notwendig.', OEGK_PAGE) == 'Es ist kein Antrag notwendig.'
    assert with_announced_list('Meine Pflichtversicherung Es ist:', 'Meine Pflichtversicherung Es ist: kein Punkt') \
        == 'Meine Pflichtversicherung Es ist:'
    assert len(with_announced_list(intro, OEGK_PAGE, limit=100)) <= 100


def test_benefit_found_by_search_reads_its_card_with_the_application_path(monkeypatch):
    """„Hilfe im Alltag“: a search excerpt of a card names the benefit; the card says how to get it."""
    def search(arguments):
        payload = search_result(content='Pflegegeld: Monatliche Geldleistung, wenn jemand ständig Hilfe braucht.')
        payload['results'][0].update(source_type='benefit', title='Pflegegeld', citation='Leistungskatalog: Pflegegeld',
                                     read={'tool': 'get_benefit', 'args': {'benefit_id': 'pflegegeld'}})
        payload['results'].append({**copy.deepcopy(payload['results'][0]), 'citation': 'Leistungskatalog: Andere',
                                   'read': {'tool': 'get_benefit', 'args': {'benefit_id': 'andere'}}})
        return payload
    benefit = example('get_benefit')
    benefit.update(name='Pflegegeld', legal_basis=[],
                   how_to_apply=['Antrag beim zuständigen Träger stellen (in der Regel jener, der die Pension auszahlt).'])
    executor = Executor({'search_knowledge': search, 'get_benefit': lambda a: copy.deepcopy(benefit)})
    body, sources = run(monkeypatch, executor,
        planner(('search_knowledge', {'query': 'Hilfe im Alltag zu Hause', 'limit': 3})),
        lambda s: quote(s, 'Zum Antrag: Antrag beim zuständigen Träger stellen'),
        'Meine Mutter braucht Hilfe im Alltag. Wie bekommt sie Unterstützung?')
    # Only the first benefit card, placed right after the search excerpt that found it.
    assert [c for c in executor.calls if c[0] == 'get_benefit'] == [('get_benefit', {'benefit_id': 'pflegegeld'}, None)]
    assert sources[1]['excerpt'].startswith('Leistung „Pflegegeld“')
    assert body['status'] == 'belegt' and 'Antrag beim zuständigen Träger' in body['aussagen'][0]['beleg']
