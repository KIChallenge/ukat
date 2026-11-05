from copy import deepcopy

import pytest

from backend.catalog_evidence import catalog_evidence


def summary():
    return {
        'form_id': 'pva_pflegegeld', 'view': 'summary',
        'title': 'Antrag auf Pflegegeld nach dem Bundespflegegeldgesetz (BPGG)',
        'authority': 'pva', 'region': 'wien',
        'purpose': 'Erstmalige Zuerkennung oder Erhöhung von Pflegegeld.',
        'attachments': ['Nachweis der Aufenthaltsberechtigung (nur bei anderer Staatsbürgerschaft)'],
        'submission': {'channels': ['post'], 'address': 'Pensionsversicherung, Testgasse 1, 1020 Wien',
                       'notes': 'Nur für das Wiener Angebot.\nBitte den gesamten Antrag unterschreiben.'},
    }


def test_summary_retains_form_title_attachment_conditions_and_original_read_arguments():
    payload = summary()
    arguments = {'form_id': 'pva_pflegegeld'}
    before = deepcopy((arguments, payload))
    hits = catalog_evidence('get_form', arguments, payload)
    assert len(hits) == 1
    hit = hits[0]
    assert hit.title == payload['title']
    assert hit.citation == 'Formularkatalog: ' + payload['title']
    for value in (payload['title'], payload['purpose'], payload['authority'], payload['region'],
                  payload['attachments'][0], payload['submission']['notes'], payload['submission']['address']):
        assert value in hit.excerpt
    assert hit.read == {'tool': 'get_form', 'args': arguments}
    assert (arguments, payload) == before
    hit.read['args']['view'] = 'fields'
    assert arguments == before[0]


def test_public_summary_whitelist_excludes_fields_private_values_and_legal_references():
    payload = summary()
    payload.update({
        'fields': [{'label': 'Familienname', 'value': 'PrivateSurname'}],
        'sections': [{'title': 'PrivateSection', 'subject': 'PrivatePerson'}],
        'account_id': 'PrivateAccount', 'draft_id': 'PrivateDraft',
        'legal_basis': [{'citation': '§ 999 UnreadLegalText', 'url': 'https://private.example/legal'}],
        'url': 'https://private.example/form.pdf',
    })
    hit = catalog_evidence('get_form', {'form_id': payload['form_id'], 'view': 'summary'}, payload)[0]
    rendered = hit.model_dump_json()
    assert 'Private' not in rendered and 'UnreadLegalText' not in rendered
    assert 'https://' not in rendered and '.pdf' not in rendered
    assert hit.citation.startswith('Formularkatalog: ')


@pytest.mark.parametrize('view', ['fields', 'summary'])
def test_fields_or_missing_purpose_are_not_summary_evidence(view):
    payload = {'form_id': 'pva_pflegegeld', 'title': 'Pflegegeldantrag', 'view': view,
               'fields': [{'label': 'Familienname', 'value': 'PrivateSurname'}]}
    assert catalog_evidence('get_form', {'form_id': payload['form_id'], 'view': view}, payload) == []


def test_list_cards_provide_titles_context_and_real_summary_read_without_partial_purpose():
    card = {'form_id': 'wien_entlastung', 'title': 'Antrag zur Entlastung in Wien',
            'authority': 'wien', 'region': 'wien',
            'purpose': 'Nur bei Pflege zu Hause und wenn die',
            'benefit_ids': ['care_benefit'], 'url': 'https://ignored.example/invented.pdf'}
    payload = {'forms': [card, {**card, 'form_id': 'pva_pflegegeld', 'title': 'Pflegegeldantrag'}]}
    before = deepcopy(payload)
    hits = catalog_evidence('list_forms', {'authority': 'wien'}, payload)
    assert len(hits) == 2
    for hit, source in zip(hits, payload['forms']):
        assert source['title'] in hit.excerpt
        assert 'Stelle: ' + source['authority'] in hit.excerpt
        assert 'Region: ' + source['region'] in hit.excerpt
        assert source['purpose'] not in hit.excerpt
        assert hit.citation == 'Formularkatalog: ' + source['title']
        assert hit.read == {'tool': 'get_form', 'args': {'form_id': source['form_id'], 'view': 'summary'}}
        assert 'https://' not in hit.model_dump_json()
    assert payload == before


@pytest.mark.parametrize('card', [{'title': 'Missing ID'}, {'form_id': '', 'title': 'Empty ID'},
                                 {'form_id': 'pva_pflegegeld', 'title': ''}])
def test_missing_real_form_identifier_or_title_never_creates_a_read_reference(card):
    assert catalog_evidence('list_forms', {}, {'forms': [card]}) == []


def test_excerpt_budget_omits_whole_optional_values_and_preserves_later_conditions():
    payload = summary()
    too_long = 'Lange Beilage: ' + 'x' * 6000 + ' (nur bei ausländischer Staatsbürgerschaft)'
    condition = 'Bescheid (nur bei einem Antrag auf Erhöhung).'
    payload['attachments'] = [too_long, condition]
    hit = catalog_evidence('get_form', {'form_id': payload['form_id']}, payload)[0]
    assert len(hit.excerpt) <= 6000
    assert 'Lange Beilage:' not in hit.excerpt
    assert condition in hit.excerpt
    assert payload['submission']['notes'] in hit.excerpt
    assert payload['purpose'] in hit.excerpt


def test_oversized_context_is_not_cut_into_a_misleading_partial_title():
    payload = summary()
    payload['title'] = 'Antrag ' + 'x' * 6000 + ' ausschließlich in Wien'
    assert catalog_evidence('get_form', {'form_id': payload['form_id']}, payload) == []


@pytest.mark.parametrize('tool', ['prefill_form', 'get_benefit', 'read_law_section', 'unknown'])
def test_other_tools_are_not_catalogue_evidence(tool):
    assert catalog_evidence(tool, {'form_id': 'pva_pflegegeld'}, summary()) == []
