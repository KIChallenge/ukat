"""Transport-independent validation from Samuel's unmodified tool contract."""
import copy
import json
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators

CONTRACT_PATH = Path(__file__).resolve().parents[1] / 'knowledge/contracts/sv-lotse-tools.schema.json'


class ContractViolation(ValueError):
    """Safe error without rejected input values or provider diagnostics."""


def _utf8_bytes(validator, limit, instance, schema):
    if isinstance(instance, str):
        try:
            valid = len(instance.encode('utf-8')) <= limit
        except UnicodeEncodeError:
            valid = False
        if not valid:
            yield ValidationError('String exceeds UTF-8 byte budget.')


StrictValidator = validators.extend(Draft202012Validator,
    {'x-max-utf8-bytes': _utf8_bytes}, type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
        'integer', lambda checker, value: type(value) is int))


def _trim(value):
    if isinstance(value, str):
        value.encode('utf-8')  # reject invalid Unicode, including unpaired surrogates
        return unicodedata.normalize('NFC',value.strip())
    if isinstance(value, dict):
        return {k: _trim(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_trim(v) for v in value]
    return value


class ContractRegistry:
    def __init__(self, path: Path = CONTRACT_PATH):
        self.contract = json.loads(path.read_text(encoding='utf-8'))
        self.tools = {tool['name']: tool for tool in self.contract['x-tools']}
        self.requests = {name: self._validator(tool['request']) for name, tool in self.tools.items()}
        self.responses = {name: self._validator(tool['response']) for name, tool in self.tools.items()}
        self.errors = self._validator('#/$defs/error')

    def _validator(self, ref):
        return StrictValidator({'$ref':ref, '$defs':self.contract['$defs']}, format_checker=FormatChecker())

    def schema(self, name: str, direction: str) -> dict:
        """Inline local refs so each MCP/OpenAPI schema is self-contained."""
        def inline(value):
            if isinstance(value, list):
                return [inline(v) for v in value]
            if not isinstance(value, dict):
                return value
            value = copy.deepcopy(value)
            if '$ref' in value:
                ref = value.pop('$ref')
                if not ref.startswith('#/$defs/'):
                    raise ValueError('Only local contract references are supported.')
                return {**inline(self.contract['$defs'][ref.split('/')[-1]]), **inline(value)}
            return {k:inline(v) for k,v in value.items()}
        tool = self.tools[name]
        return inline({'$ref':tool[direction]})

    def validate_request(self, name: str, arguments: dict) -> dict:
        try:
            result = _trim(arguments)
            self.requests[name].validate(result)
            return result
        except (KeyError, ValidationError, UnicodeError, RecursionError):
            raise ContractViolation('Arguments do not match the tool contract.') from None

    def validate_response(self, name: str, payload: dict) -> None:
        try:
            (self.errors if 'error' in payload else self.responses[name]).validate(payload)
            if name == 'search_knowledge' and 'error' not in payload:
                for passage in payload['results']:
                    end = passage['offset'] + len(passage['content'])
                    if (end > passage['total_chars']
                        or passage['next_offset'] != (end if end < passage['total_chars'] else None)
                        or passage['content_complete'] != (passage['offset'] == 0 and end == passage['total_chars'])):
                        raise ContractViolation('Invalid source text window.')
                partial = any(s['state'] == 'unavailable' or s['degraded'] for s in payload['source_status'].values())
                if payload['partial'] != partial:
                    raise ContractViolation('Invalid partial-source status.')
        except (KeyError, TypeError, ValidationError, UnicodeError):
            raise ContractViolation('Result does not match the tool contract.') from None
