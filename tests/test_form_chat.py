"""Form preparation inside the chat: which form → which data → missing fields → PDF draft."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from backend.form_chat import CONFIRM, FINISH, FROM_CHAT, FROM_DOCUMENTS, FormChat, is_form_request, recipient
from backend.tool_service import ToolOutcome

PVA_ADDRESS = 'Pensionsversicherungsanstalt, Hauptstelle, Friedrich-Hillegeist-Straße 1, 1020 Wien'
FORMS = [{'form_id': 'pva_pflegegeld', 'title': 'Antrag auf Pflegegeld', 'purpose': 'Pflegegeld beantragen'},
         {'form_id': 'sv_reha_kur_antrag', 'title': 'Antrag auf Rehabilitation', 'purpose': 'Reha beantragen'}]


@pytest.mark.parametrize('text', ['Kannst du mir ein Formular vorbereiten?', 'Bitte füll mir den Pflegegeldantrag aus',
                                  'Ich möchte den Antrag auf Reha ausfüllen', 'Kannst du mir helfen, ein Formular auszufüllen?'])
def test_form_requests(text):
    assert is_form_request(text)


@pytest.mark.parametrize('text', ['Was ist Pflegegeld?', 'Welche Formulare gibt es für die Reha?',
                                  'Bitte kein Formular ausfüllen', 'Wie beantrage ich eine Kur?'])
def test_not_form_requests(text):
    assert not is_form_request(text)


class Store:
    def __init__(self):
        self.flow = None
        self.sent = []

    def add_sent_document(self, principal, record):
        self.sent.insert(0, json.loads(json.dumps(record)))
        return True

    def form_flow(self, principal):
        return self.flow

    def save_form_flow(self, principal, flow):
        self.flow = json.loads(json.dumps(flow)) if flow else None


class Service:
    """prefill_form fake: family name and birth date are required."""
    def __init__(self):
        self.calls = []
        self.values = {}

    async def execute(self, name, arguments, *, account_id=None):
        self.calls.append((name, arguments, account_id))
        if name == 'list_forms':
            return ToolOutcome({'forms': FORMS})
        if name == 'get_form' and arguments.get('view', 'summary') == 'summary':
            return ToolOutcome({'form_id': arguments['form_id'], 'title': 'x', 'view': 'summary', 'authority': 'pva',
                                'submission': {'channels': ['post'], 'address': PVA_ADDRESS}, 'sections': []})
        assert name == 'prefill_form' and account_id == 'principal'
        for v in arguments.get('values', []):
            self.values[v.get('key') or v['field_id']] = v['value']
        fields = [('person.family_name', 'Familienname', 'Wie lautet Ihr Familienname?'),
                  ('person.birth_date', 'Geburtsdatum', 'Wann sind Sie geboren?')]
        filled = [{'field_id': k, 'label': label, 'value': self.values[k], 'origin': 'user_stated'}
                  for k, label, _ in fields if k in self.values]
        missing = [{'field_id': k, 'label': label, 'canonical_key': k, 'ask': ask}
                   for k, label, ask in fields if k not in self.values]
        return ToolOutcome({'draft_id': 'd_abcdef12', 'form_id': arguments['form_id'], 'revision': 1,
                            'status': 'incomplete' if missing else 'ready_for_review', 'filled': filled,
                            'missing_required': missing, 'needs_confirmation': [], 'conflicts': [], 'rejected': [],
                            'left_for_others': [{'section_id': 'arzt', 'title': 'Ärztlicher Teil', 'filled_by': 'physician'}],
                            'file': {'file_ref': 'f_0123456789abcdef', 'filename': 'x.pdf', 'bytes': 10}})


class Assistant:
    settings = SimpleNamespace(openai_model='test-model')

    def __init__(self, choices):
        self.choices = list(choices)
        self.inputs = []

    async def complete(self, body, meter):
        self.inputs.append((body['response_format']['json_schema']['name'], json.loads(body['messages'][1]['content'])))
        return {'finish_reason': 'stop', 'message': {'content': json.dumps(self.choices.pop(0))}}


def run(coro):
    return asyncio.run(coro)


def make(choices, documents=()):
    store, service = Store(), Service()
    docs = SimpleNamespace(executor=SimpleNamespace(user_documents=lambda user: {'documents': [
        {'document_id': d, 'extraction_status': 'ready'} for d in documents]}))
    chat = FormChat(Assistant(choices), lambda: store, lambda: service, docs)
    return chat, store, service


def test_generic_request_asks_which_form_then_which_data_then_missing_fields():
    chat, store, service = make([{'form_id': 'keins'},
                                 {'werte': [{'id': 'person.family_name', 'wert': 'Muster'}]}],
                                documents=['doc_0123456789abcdef'])
    first = run(chat.start('principal', 'u:anna', 'Kannst du mir ein Formular vorbereiten?', None))
    assert first.status == 'rueckfrage' and first.rueckfrage.optionen == ['Antrag auf Pflegegeld', 'Antrag auf Rehabilitation']
    assert store.flow == {'schritt': 'waehlen'}

    # Clicking a quick reply picks the form without a model call.
    second = run(chat.continue_flow('principal', 'u:anna', store.flow, 'Antrag auf Pflegegeld', None))
    assert second.status == 'rueckfrage' and second.rueckfrage.optionen == [FROM_DOCUMENTS, FROM_CHAT]
    assert 'Familienname' in second.rueckfrage.warum and store.flow['schritt'] == 'quelle'

    third = run(chat.continue_flow('principal', 'u:anna', store.flow, FROM_DOCUMENTS, None))
    assert service.calls[-1][1]['document_ids'] == ['doc_0123456789abcdef']
    assert third.status == 'formular' and third.formular['file_ref'] == 'f_0123456789abcdef'
    assert 'Wie lautet Ihr Familienname?' in third.antwort and third.vorschlaege == [FINISH]
    assert 'Ärztlicher Teil' in third.antwort

    fourth = run(chat.continue_flow('principal', 'u:anna', store.flow, 'Ich heiße Anna Muster', None))
    assert service.values == {'person.family_name': 'Muster'}
    assert fourth.formular['ausgefuellt'] == 1 and fourth.formular['fehlend'] == 1
    name, payload = chat.assistant.inputs[-1]
    assert name == 'form_values' and [f['id'] for f in payload['felder']] == ['person.family_name', 'person.birth_date']
    assert [f['field_id'] for f in store.flow['open']] == ['person.birth_date']
    assert store.flow['schritt'] == 'werte'


def test_named_form_is_taken_directly_and_completion_offers_sending():
    chat, store, service = make([{'form_id': 'pva_pflegegeld'},
                                 {'werte': [{'id': 'person.family_name', 'wert': 'Muster'},
                                            {'id': 'person.birth_date', 'wert': '1950-01-02'}]}])
    first = run(chat.start('principal', 'u:anna', 'Bitte füll mir den Pflegegeldantrag aus', None))
    assert first.rueckfrage.optionen == [FROM_CHAT]  # no documents uploaded
    done = run(chat.continue_flow('principal', 'u:anna', store.flow, 'Anna Muster, geboren am 2.1.1950', None))
    assert done.formular['vollstaendig'] is True and done.vorschlaege == ['An PVA senden']
    assert store.flow == {'schritt': 'senden', 'form_id': 'pva_pflegegeld', 'titel': 'Antrag auf Pflegegeld',
                          'draft_id': 'd_abcdef12', 'stelle': {'institution': 'PVA', 'empfaenger': PVA_ADDRESS, 'kanal': 'post'}}
    assert 'Muster' not in json.dumps(store.flow)

    sent = run(chat.continue_flow('principal', 'u:anna', store.flow, 'An PVA senden', None))
    assert sent.status == 'direkt' and store.flow is None
    assert 'Demo' in sent.antwort and 'nichts wirklich an die PVA' in sent.antwort and PVA_ADDRESS in sent.antwort
    assert 'Gesendete Dokumente' in sent.antwort and 'PDF-Entwurf' in sent.antwort
    record = store.sent[0]
    assert sent.gesendet == record and set(record) == {'id', 'form_id', 'titel', 'institution', 'empfaenger', 'kanal',
                                                       'draft_id', 'gesendet_am', 'status'}
    assert record['institution'] == 'PVA' and record['kanal'] == 'post' and record['draft_id'] == 'd_abcdef12'
    assert record['status'] == 'Demo-Übermittlung' and record['gesendet_am'].endswith('+00:00')
    assert 'Muster' not in json.dumps(record)


@pytest.mark.parametrize('message', ['senden', 'Bitte absenden', 'ja, abschicken', 'jetzt einreichen'])
def test_send_phrasing_is_accepted(message):
    chat, store, _ = make([])
    store.flow = {'schritt': 'senden', 'form_id': 'pva_pflegegeld', 'titel': 'Antrag auf Pflegegeld', 'draft_id': 'd_abcdef12'}
    answer = run(chat.continue_flow('principal', 'u:anna', store.flow, message, None))
    assert answer.gesendet['institution'] == 'zuständige Stelle' and len(store.sent) == 1 and store.flow is None


@pytest.mark.parametrize('message', ['Wie hoch ist das Pflegegeld?', 'Noch nicht senden', 'Danke'])
def test_other_message_leaves_the_send_step(message):
    chat, store, _ = make([])
    store.flow = {'schritt': 'senden', 'form_id': 'pva_pflegegeld', 'titel': 'Antrag auf Pflegegeld', 'draft_id': 'd_abcdef12'}
    assert run(chat.continue_flow('principal', 'u:anna', store.flow, message, None)) is None
    assert store.flow is None and store.sent == []


def test_cancel_in_send_step_just_clears_it():
    chat, store, _ = make([])
    store.flow = {'schritt': 'senden', 'form_id': 'pva_pflegegeld', 'titel': 'Antrag auf Pflegegeld'}
    assert run(chat.continue_flow('principal', 'u:anna', store.flow, 'abbrechen', None)).status == 'direkt'
    assert store.flow is None and store.sent == []


@pytest.mark.parametrize('address,authority,short', [
    (PVA_ADDRESS, None, 'PVA'), ('Österreichische Gesundheitskasse, Wienerbergstraße 15-19, 1100 Wien', None, 'ÖGK'),
    ('Fonds Soziales Wien – Kund:innenservice, Guglgasse 7–9, 1030 Wien', None, 'FSW'), ('', 'oegk', 'ÖGK'),
    ('Magistrat Linz, Hauptplatz 1', None, 'Magistrat Linz'), ('', None, 'zuständige Stelle')])
def test_recipient_short_names(address, authority, short):
    assert recipient(address, authority) == short


def test_cancel_finish_and_leaving_the_flow():
    chat, store, _ = make([{'form_id': 'pva_pflegegeld'}, {'werte': []}, {'werte': []}])
    run(chat.start('principal', 'u:anna', 'Bitte füll mir den Pflegegeldantrag aus', None))
    run(chat.continue_flow('principal', 'u:anna', store.flow, FROM_CHAT, None))
    # A new question leaves the flow; the normal chat answers it.
    assert run(chat.continue_flow('principal', 'u:anna', store.flow, 'Wie hoch ist das Pflegegeld?', None)) is None
    assert store.flow is None

    run(chat.start('principal', 'u:anna', 'Bitte füll mir den Pflegegeldantrag aus', None))
    assert run(chat.continue_flow('principal', 'u:anna', store.flow, 'abbrechen', None)).status == 'direkt'
    assert store.flow is None


def test_finish_keeps_incomplete_draft():
    chat, store, _ = make([{'form_id': 'pva_pflegegeld'}])
    run(chat.start('principal', 'u:anna', 'Bitte füll mir den Pflegegeldantrag aus', None))
    store.flow['schritt'] = 'werte'
    done = run(chat.continue_flow('principal', 'u:anna', store.flow, FINISH, None))
    # An unfinished draft is not offered for sending.
    assert done.status == 'formular' and done.vorschlaege == [] and store.flow is None
    assert CONFIRM not in done.antwort


def test_choice_fields_offer_their_options_and_take_the_option_value():
    chat, store, service = make([{'form_id': 'pva_pflegegeld'}])
    original = service.execute

    async def execute(name, arguments, *, account_id=None):
        if name == 'get_form' and arguments.get('view') != 'fields':
            return ToolOutcome({'form_id': 'pva_pflegegeld', 'title': 'x', 'view': 'summary',
                                'sections': [{'section_id': 'antragsart', 'title': 'Art', 'filled_by': 'applicant'}]})
        if name == 'get_form':
            return ToolOutcome({'form_id': 'pva_pflegegeld', 'title': 'x', 'view': 'fields', 'next_field_offset': None,
                                'fields': [{'field_id': 'person.family_name', 'options': [
                                    {'value': '01', 'label': 'Zuerkennung (erster Antrag)'},
                                    {'value': '02', 'label': 'Erhöhung'}]}]})
        return await original(name, arguments, account_id=account_id)

    service.execute = execute
    run(chat.start('principal', 'u:anna', 'Bitte füll mir den Pflegegeldantrag aus', None))
    answer = run(chat.continue_flow('principal', 'u:anna', store.flow, FROM_CHAT, None))
    assert answer.vorschlaege == ['Zuerkennung (erster Antrag)', 'Erhöhung']
    run(chat.continue_flow('principal', 'u:anna', store.flow, 'Zuerkennung (erster Antrag)', None))
    assert service.values['person.family_name'] == '01'


def test_describing_needs_with_nicht_mehr_does_not_cancel():
    from backend.form_chat import is_cancel
    assert not is_cancel('Sie kann nicht mehr allein einkaufen, kochen und sich waschen')
    assert is_cancel('Ich will das Formular nicht mehr ausfüllen') and is_cancel('abbrechen')


@pytest.mark.parametrize('history,memories,short', [
    (['Mutter war Bäuerin, Pension von der SVS. Wo Pflegegeld beantragen?'], [], 'SVS'),
    ([], ['Mutter bezieht eine Pension der BVAEB'], 'BVAEB'),
    (['Welcher Pensionsträger?', 'SVS'], [], 'SVS'),
    # The newest statement counts; the PVA or ÖGK keeps the form's own carrier.
    (['Pension von der SVS', 'Nein, sie bekommt die Pension von der PVA'], [], 'PVA'),
    (['Ich bin bei der ÖGK versichert'], [], 'PVA'),
    # Implied only (occupation): no evidence of the pension carrier, stays with the form.
    (['Meine Mutter war Landwirtin'], [], 'PVA'),
    ([], [], 'PVA'),
])
def test_pva_form_goes_to_the_pension_carrier_the_person_named(history, memories, short):
    chat, store, _ = make([{'form_id': 'pva_pflegegeld'},
                           {'werte': [{'id': 'person.family_name', 'wert': 'Muster'},
                                      {'id': 'person.birth_date', 'wert': '1950-01-02'}]}])
    store.history = lambda principal: [{'frage': q, 'antwort': {}} for q in history]
    run(chat.start('principal', 'u:anna', 'Kannst du mir den Pflegegeld-Antrag ausfüllen?', None, memories))
    done = run(chat.continue_flow('principal', 'u:anna', store.flow, 'Anna Muster, geboren am 2.1.1950', None))
    assert done.vorschlaege == [f'An {short} senden']
    assert store.flow['stelle']['empfaenger'] == ('' if short != 'PVA' else PVA_ADDRESS)
    sent = run(chat.continue_flow('principal', 'u:anna', store.flow, f'An {short} senden', None))
    assert store.sent[0]['institution'] == short and f'nichts wirklich an die {short}' in sent.antwort
    if short != 'PVA':
        assert store.sent[0]['empfaenger'] == '' and 'Friedrich-Hillegeist' not in sent.antwort
