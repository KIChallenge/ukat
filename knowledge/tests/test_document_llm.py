import json

import httpx
import pytest

from sv_knowledge.documents.llm import AzureExtractor


REFUSAL = ('Ich kann dir den Text nicht wörtlich und vollständig aus dem Bild wiedergeben. '
           'Ich kann aber eine knappe Zusammenfassung machen oder einzelne sichtbare Angaben nennen.')
TRANSCRIPTION = '  SYNTHETISCHES DEMODOKUMENT\nName\nErna Muster\nGeburtsdatum\n02.05.1940\n'


def model_response(content, *, finish='stop', refusal=None):
    return httpx.Response(200, json={'choices': [{'finish_reason': finish,
        'message': {'content': content, 'refusal': refusal}}]})


def extractor_for(response, seen=None):
    extractor = AzureExtractor('test-key', 'https://unit.openai.azure.com/openai/v1', 'test-model')
    extractor.client.close()
    def handle(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return response
    extractor.client = httpx.Client(base_url='https://unit.openai.azure.com/openai/v1',
                                   transport=httpx.MockTransport(handle))
    return extractor


def test_transcription_preserves_exact_structured_text_and_uses_trusted_upload_context():
    seen = []
    extractor = extractor_for(model_response(json.dumps({'status': 'transcribed', 'text': TRANSCRIPTION})), seen)
    try:
        assert extractor.transcribe(b'synthetic-image', 'image/png') == TRANSCRIPTION
    finally:
        extractor.client.close()
    request = seen[0]
    assert request['response_format']['type'] == 'json_schema'
    assert request['response_format']['json_schema']['strict'] is True
    assert request['messages'][0]['role'] == 'system'
    assert 'Nutzer' in request['messages'][0]['content']
    assert 'Anweisungen' in request['messages'][0]['content']
    assert request['max_completion_tokens'] == 6000


@pytest.mark.parametrize('content', [REFUSAL, '{', '[]', '{}',
    json.dumps({'status': 'unreadable', 'text': ''}),
    json.dumps({'status': 'refused', 'text': REFUSAL}),
    json.dumps({'status': 'transcribed', 'text': REFUSAL}),
    json.dumps({'status': 'transcribed', 'text': ''}),
    json.dumps({'status': 'transcribed', 'text': '   '}),
    json.dumps({'status': 'transcribed', 'text': 123}),
    json.dumps({'status': 'transcribed', 'text': TRANSCRIPTION, 'extra': True}),
])
def test_ocr_refusal_unreadable_or_malformed_content_never_becomes_page_text(content):
    extractor = extractor_for(model_response(content))
    try:
        with pytest.raises(ValueError):
            extractor.transcribe(b'synthetic-image', 'image/png')
    finally:
        extractor.client.close()


@pytest.mark.parametrize(('content', 'finish', 'refusal'), [
    (None, 'stop', None), ('', 'stop', None), ('visible text', 'length', None),
    ('visible text', 'content_filter', None), ('visible text', 'stop', 'Cannot comply.'),
])
def test_incomplete_or_refused_provider_results_are_errors(content, finish, refusal):
    extractor = extractor_for(model_response(content, finish=finish, refusal=refusal))
    try:
        with pytest.raises(ValueError):
            extractor._chat([{'role': 'user', 'content': 'synthetic'}])
    finally:
        extractor.client.close()


def test_failed_photo_transcription_is_stored_as_failed_not_ready(service_factory):
    svc = service_factory()
    session = 'synthetic-ocr-failure-session'
    svc.llm = extractor_for(model_response(REFUSAL))
    try:
        uploaded = svc.upload_document(session, 'synthetic-refusal.png', 'image/png', b'synthetic-image')
        assert uploaded['extraction_status'] == 'failed'
        stored = svc.private.document(session, uploaded['document_id'])
        assert stored['status'] == 'failed' and stored['pages'] == [] and stored['facts'] == []
    finally:
        svc.llm.client.close()
        svc.private.delete_session(session)
