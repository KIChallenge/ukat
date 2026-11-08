import json
from pathlib import Path

import pytest

from backend.contracts import ContractRegistry, ContractViolation

CASES = json.loads(Path('knowledge/contracts/sv-lotse-tools.examples.json').read_text(encoding='utf-8'))

@pytest.mark.parametrize('case', CASES['request_cases'], ids=lambda c: c['name'])
def test_samuels_request_contract_cases(case):
    registry = ContractRegistry()
    if case['valid']:
        result = registry.validate_request(case['tool'], case['input'])
        if 'normalized_query' in case:
            assert result['query'] == case['normalized_query']
    else:
        with pytest.raises(ContractViolation):
            registry.validate_request(case['tool'], case['input'])

@pytest.mark.parametrize('case', CASES['response_cases'], ids=lambda c: c['name'])
def test_samuels_response_contract_cases(case):
    ContractRegistry().validate_response(case['tool'], case['output'])


def test_strict_integer_utf8_budget_and_sanitized_validation_errors():
    registry = ContractRegistry()
    for args in [{'query':'Reha','limit':1.0}, {'query':'ä'*257}, {'query':'secret-person','extra':'private-form-value'}]:
        with pytest.raises(ContractViolation) as error:
            registry.validate_request('search_knowledge', args)
        assert 'secret-person' not in str(error.value)
        assert 'private-form-value' not in str(error.value)
    assert len(registry.tools) == 14
