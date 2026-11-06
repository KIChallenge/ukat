"""Form preparation in the chat: the form follows the conversation, documents are proposed for confirmation.

The end-to-end test runs the real sv-knowledge service (document upload, rule extraction,
prefill_form, PDF) with a synthetic form and a synthetic discharge letter ("Maria Muster").
"""
import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import pymupdf
import pytest

from backend.plan import step
from backend.form_chat import CONFIRM, FROM_DOCUMENTS, FormChat, is_confirm, is_rejection, names_form
from backend.runtime import LibraryRuntime
from backend.tool_service import ToolOutcome
from tests.test_form_chat import FORMS, Assistant, Service, Store

PRINCIPAL = 'principal'


def run(coro):
    return asyncio.run(coro)


def cited(tool, **args):
    return {'id': 'q1', 'title': 'x', 'excerpt': 'x', 'citation': 'x', 'read': {'tool': tool, 'args': args}}


class ContextStore(Store):
    def __init__(self, history=(), plan=None):
        super().__init__()
        self.turns, self.stored_plan = list(history), plan

    def history(self, principal):
        return self.turns

    def plan(self, principal):
        return json.dumps(self.stored_plan) if self.stored_plan else None


class BenefitService(Service):
    BENEFITS = {'medizinische_rehabilitation': ['sv_reha_kur_antrag'], 'pflegegeld': ['pva_pflegegeld'],
                'fsw': ['pva_pflegegeld', 'sv_reha_kur_antrag']}

    async def execute(self, name, arguments, *, account_id=None):
        if name == 'get_benefit':
            self.calls.append((name, arguments, account_id))
            return ToolOutcome({'benefit_id': arguments['benefit_id'], 'forms': self.BENEFITS[arguments['benefit_id']]})
        return await super().execute(name, arguments, account_id=account_id)


def chat_with(history=(), plan=None, choices=()):
    store, service = ContextStore(history, plan), BenefitService()
    chat = FormChat(Assistant(choices), lambda: store, lambda: service, None)
    return chat, store, service


def turn(frage, **antwort):
    return {'frage': frage, 'antwort': {'status': 'beantwortet', 'antwort': 'x', 'quellen': [], **antwort}}


REHA_TALK = [turn('Was ist Pflegegeld?', quellen=[cited('get_benefit', benefit_id='pflegegeld')]),
             turn('Und wie komme ich zu einer Reha?', quellen=[cited('get_benefit', benefit_id='medizinische_rehabilitation')])]


def test_generic_request_after_reha_talk_takes_the_reha_form_without_a_model_call():
    chat, store, service = chat_with(REHA_TALK)
    answer = run(chat.start(PRINCIPAL, None, 'Ja, kannst du mir den Antrag ausfüllen?', None))
    assert store.flow['form_id'] == 'sv_reha_kur_antrag' and 'Rehabilitation' in answer.antwort
    assert chat.assistant.inputs == []  # nothing for the model to guess


def test_context_from_cited_form_draft_and_step_plan():
    chat, store, _ = chat_with([turn('Welches Formular brauche ich?', quellen=[cited('get_form', form_id='pva_pflegegeld')])])
    run(chat.start(PRINCIPAL, None, 'Bitte füll mir das Formular aus', None))
    assert store.flow['form_id'] == 'pva_pflegegeld'

    # A clarification as the last answer: the step plan still knows the open application step.
    plan = {'version': 2, 'steps': [
        step('leistung:medizinische_rehabilitation', 'leistung', 'Reha', benefit_id='medizinische_rehabilitation'),
        step('antrag:sv_reha_kur_antrag', 'antrag', 'Antrag: Reha', benefit_id='medizinische_rehabilitation',
             form_id='sv_reha_kur_antrag')]}
    chat, store, service = chat_with([turn('Hilfe?', status='rueckfrage')], plan)
    run(chat.start(PRINCIPAL, None, 'Kannst du mir den Antrag vorbereiten?', None))
    assert store.flow['form_id'] == 'sv_reha_kur_antrag' and not any(c[0] == 'get_benefit' for c in service.calls)


def test_named_form_wins_over_the_conversation_and_model_cannot_drift():
    chat, store, _ = chat_with(REHA_TALK, choices=[{'form_id': 'pva_pflegegeld'}])
    run(chat.start(PRINCIPAL, None, 'Füll mir bitte den Pflegegeldantrag aus', None))
    assert store.flow['form_id'] == 'pva_pflegegeld'
    name, payload = chat.assistant.inputs[0]
    assert name == 'form_choice' and payload['gespraech_formular'] == 'sv_reha_kur_antrag'

    # The message names no form, yet the model picks another one: the conversation's form stays.
    chat, store, _ = chat_with(REHA_TALK, choices=[{'form_id': 'pva_pflegegeld'}])
    run(chat.start(PRINCIPAL, None, 'Kannst du den Antrag für meine Mutter ausfüllen, die Reha ist dringend?', None))
    assert store.flow['form_id'] == 'sv_reha_kur_antrag'


def test_several_forms_of_one_benefit_or_no_context_ask_with_the_conversation_forms_first():
    chat, store, _ = chat_with([turn('FSW?', quellen=[cited('get_benefit', benefit_id='fsw')])])
    answer = run(chat.start(PRINCIPAL, None, 'Kannst du mir den Antrag ausfüllen?', None))
    assert store.flow == {'schritt': 'waehlen'} and answer.rueckfrage.optionen == [f['title'] for f in FORMS]
    assert chat.assistant.inputs == []

    chat, store, _ = chat_with(choices=[{'form_id': 'keins'}])
    answer = run(chat.start(PRINCIPAL, None, 'Kannst du mir ein Formular vorbereiten?', None))
    assert store.flow == {'schritt': 'waehlen'}


def test_names_form_and_negated_confirmation():
    reha, pflege = FORMS[1], FORMS[0]
    assert names_form('den Antrag für die Reha bitte', reha) and not names_form('den Antrag bitte', reha)
    assert names_form('Pflegegeldantrag', pflege) and not names_form('Kannst du mir den Antrag ausfüllen?', pflege)
    assert is_confirm(CONFIRM) and is_confirm('Ja, passt') and is_confirm('stimmt so')
    assert not is_confirm('Stimmt nicht') and not is_confirm('Ja, aber das Geburtsdatum ist falsch')
    assert is_rejection('Stimmt nicht') and is_rejection('Nein') and is_rejection('Das Geburtsdatum ist falsch')
    assert not is_rejection(CONFIRM) and not is_rejection('Ich heiße Anna Muster')


# -- end to end with the real knowledge service ------------------------------------------------

LETTER = """Krankenhaus-Entlassungsbrief
1. Patientinnendaten
Name
Maria Muster
Geburtsdatum
14.03.1948
Wohnadresse
Musterweg 7, 8010 Graz
7. Empfehlung
Empfehlung: Stationäre Rehabilitation nach der Operation."""

FIELDS = {'Familienname': {'key': 'person.family_name', 'required': True},
          'Vorname': {'key': 'person.given_name', 'required': True},
          'Geburtsdatum': {'key': 'person.birth_date', 'required': True},
          'Name komplett': {'compose': '{person.family_name} {person.given_name}', 'label': 'Name (Familienname Vorname)'},
          'Telefon': {'key': 'person.phone', 'required': True, 'label': 'Telefonnummer'}}


def pdf_with(lines=(), widgets=()):
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((40, 50 + 13 * i), line, fontsize=9)
    for i, name in enumerate(widgets):
        widget = pymupdf.Widget()
        widget.field_name, widget.field_type = name, pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.rect = pymupdf.Rect(20, 300 + 30 * i, 250, 325 + 30 * i)
        page.add_widget(widget)
    return doc.tobytes()


@pytest.fixture
def knowledge(tmp_path):
    from sv_knowledge import db
    from sv_knowledge.config import load_settings
    from sv_knowledge.forms.registry import load_form
    from sv_knowledge.tools import KnowledgeService

    settings = replace(load_settings(), var_dir=tmp_path, db_path=tmp_path / 'knowledge.sqlite',
                       embeddings_cache_path=tmp_path / 'embeddings.sqlite', qdrant_path=tmp_path / 'qdrant',
                       collection_alias='form_context_test', voyage_api_key=None, private_db_path=tmp_path / 'private.sqlite')
    conn = db.create(settings.db_path)
    conn.commit()
    conn.close()
    svc = KnowledgeService(settings)
    svc.llm = None  # rule extraction only, no model
    (tmp_path / 'forms').mkdir()
    for form in FORMS:
        template = tmp_path / 'forms' / f'{form["form_id"]}.pdf'
        template.write_bytes(pdf_with(widgets=list(FIELDS)))
        svc.form_registry[form['form_id']] = load_form(
            {'form_id': form['form_id'], 'title': form['title'], 'file': 'synthetic.pdf', 'authority': 'pva'},
            {'purpose': form['purpose'], 'benefit_ids': [], 'submission': {'channels': ['post']}, 'attachments': [],
             'sections': [{'id': 'person', 'title': 'Angaben', 'fields': list(FIELDS)}], 'fields': FIELDS}, template)
    return svc


class KnowledgeTools:
    """ToolService stand-in: the private tools run in the demo session, like DemoExecutor."""
    def __init__(self, svc):
        self.svc = svc

    async def execute(self, name, arguments, *, account_id=None):
        result = self.svc.call(name, arguments, session=account_id)
        return ToolOutcome(result, status=400 if 'error' in result else 200)


def test_documents_are_proposed_for_confirmation_end_to_end(knowledge):
    from sv_knowledge.forms.pdf import read_values

    user, session = 'u:maria@example.at', 'demo-session-form-context-01'
    upload = knowledge.upload_user_document(user, 'entlassungsbrief.pdf', 'application/pdf', pdf_with(LETTER.split('\n')))
    assert upload['extraction_status'] == 'ready'
    knowledge.link_session_user(session, user)  # as the demo chat does for the signed-in account

    store = ContextStore([turn('Reha?', quellen=[cited('get_form', form_id='sv_reha_kur_antrag')])])
    assistant = Assistant([{'werte': [{'id': 'person.phone', 'wert': '06601234567'}]}])
    chat = FormChat(assistant, lambda: store, lambda: KnowledgeTools(knowledge),
                    SimpleNamespace(executor=LibraryRuntime(knowledge)))

    first = run(chat.start(session, user, 'Ja, kannst du mir den Antrag ausfüllen?', None))
    assert store.flow['form_id'] == 'sv_reha_kur_antrag' and first.rueckfrage.optionen[0] == FROM_DOCUMENTS

    proposed = run(chat.continue_flow(session, user, store.flow, FROM_DOCUMENTS, None))
    assert proposed.status == 'formular' and proposed.vorschlaege == [CONFIRM]
    assert 'aus Ihren Unterlagen vorgeschlagen' in proposed.antwort
    for value in ('Familienname: Muster', 'Vorname: Maria', 'Geburtsdatum: 14.03.1948', 'Muster Maria'):
        assert value in proposed.antwort
    assert 'Eingetragen' not in proposed.antwort  # nothing counts as filled before the person confirms
    assert proposed.formular['vollstaendig'] is False and proposed.formular['zu_bestaetigen'] == 4
    assert 'Telefonnummer' in proposed.antwort

    confirmed = run(chat.continue_flow(session, user, store.flow, CONFIRM, None))
    assert 'Eingetragen: Familienname, Vorname, Geburtsdatum, Name (Familienname Vorname).' in confirmed.antwort
    assert confirmed.formular['zu_bestaetigen'] == 0 and assistant.inputs == []

    done = run(chat.continue_flow(session, user, store.flow, 'Meine Telefonnummer ist 0660 1234567', None))
    assert done.formular['vollstaendig'] is True and store.flow['schritt'] == 'senden'
    assert done.vorschlaege and done.vorschlaege[0].startswith('An ') and done.vorschlaege[0].endswith(' senden')
    _, data = knowledge.private.get_pdf(session, done.formular['file_ref'])
    values = read_values(data)
    assert values['Familienname'] == 'Muster' and values['Vorname'] == 'Maria' and values['Telefon']
    # The model only ever saw field labels, never the values from the letter.
    seen = json.dumps(assistant.inputs, ensure_ascii=False)
    assert 'Muster' not in seen and '1948' not in seen and 'Maria' not in seen


def test_correction_of_a_proposed_document_value(knowledge):
    user, session = 'u:maria@example.at', 'demo-session-form-context-02'
    knowledge.upload_user_document(user, 'brief.pdf', 'application/pdf', pdf_with(LETTER.split('\n')))
    knowledge.link_session_user(session, user)
    store = ContextStore()
    assistant = Assistant([{'form_id': 'sv_reha_kur_antrag'}, {'werte': []},
                           {'werte': [{'id': 'person.given_name', 'wert': 'Marianne'}]}])
    chat = FormChat(assistant, lambda: store, lambda: KnowledgeTools(knowledge),
                    SimpleNamespace(executor=LibraryRuntime(knowledge)))
    run(chat.start(session, user, 'Bitte füll mir den Reha-Antrag aus', None))
    run(chat.continue_flow(session, user, store.flow, 'Nimm die Daten aus meinem Entlassungsbrief', None))
    assert 'Vorname' in [f['label'] for f in store.flow['open']]
    corrected = run(chat.continue_flow(session, user, store.flow, 'Nein, der Vorname ist Marianne', None))
    assert '- Vorname: Maria\n' not in corrected.antwort and 'Familienname: Muster' in corrected.antwort
    assert 'Eingetragen: Vorname' in corrected.antwort and '- Vorname: Maria → Marianne' in corrected.antwort


def chat_for(knowledge, choices, documents=None):
    store = ContextStore()
    assistant = Assistant(choices)
    return FormChat(assistant, lambda: store, lambda: KnowledgeTools(knowledge), documents), store, assistant


def test_corrections_of_filled_values_replace_them_and_show_old_and_new(knowledge):
    from sv_knowledge.forms.pdf import read_values

    session = 'demo-session-form-context-03'
    chat, store, assistant = chat_for(knowledge, [
        {'form_id': 'sv_reha_kur_antrag'},
        {'werte': [{'id': 'person.family_name', 'wert': 'Muster'}, {'id': 'person.given_name', 'wert': 'Maria'},
                   {'id': 'person.birth_date', 'wert': '1940-05-02'}]},
        {'werte': []},  # "Stimmt nicht" names no value
        {'werte': [{'id': 'person.given_name', 'wert': 'Anna'}]},
        {'werte': [{'id': 'person.given_name', 'wert': 'Annemarie'}]}])
    run(chat.start(session, None, 'Bitte füll mir den Reha-Antrag aus', None))
    run(chat.continue_flow(session, None, store.flow, 'Ich schreibe die Angaben hier', None))
    filled = run(chat.continue_flow(session, None, store.flow, 'Ich heiße Maria Muster, geboren am 02.05.1940.', None))
    assert 'Eingetragen: Familienname, Vorname, Geburtsdatum' in filled.antwort
    # Filled values stay correctable; the composed name follows its parts and is not offered.
    assert [f['label'] for f in store.flow['ausgefuellt']] == ['Familienname', 'Vorname', 'Geburtsdatum']
    assert 'Maria' not in json.dumps(store.flow, ensure_ascii=False)  # the flow state holds no values

    which = run(chat.continue_flow(session, None, store.flow, 'Stimmt nicht', None))
    assert which.status == 'rueckfrage' and which.antwort == 'Welche Angabe stimmt nicht?'
    assert which.rueckfrage.optionen == ['Familienname', 'Vorname', 'Geburtsdatum']
    calls = len(assistant.inputs)
    value = run(chat.continue_flow(session, None, store.flow, 'Vorname', None))
    assert value.status == 'rueckfrage' and 'Bisher steht im Entwurf: Maria.' in value.antwort
    assert len(assistant.inputs) == calls  # picking the field needs no model call

    corrected = run(chat.continue_flow(session, None, store.flow, 'Anna', None))
    name, payload = assistant.inputs[-1]
    assert name == 'form_values' and payload['gefragtes_feld'] == 'Vorname' and payload['felder'][0]['label'] == 'Vorname'
    assert 'ich habe Ihre Korrektur übernommen' in corrected.antwort and '- Vorname: Maria → Anna' in corrected.antwort
    _, data = knowledge.private.get_pdf(session, corrected.formular['file_ref'])
    assert read_values(data)['Vorname'] == 'Anna' and read_values(data)['Name komplett'] == 'Muster Anna'

    # A direct correction without the "Stimmt nicht" detour.
    direct = run(chat.continue_flow(session, None, store.flow, 'Mein Vorname ist Annemarie.', None))
    assert '- Vorname: Anna → Annemarie' in direct.antwort
    _, data = knowledge.private.get_pdf(session, direct.formular['file_ref'])
    assert read_values(data)['Vorname'] == 'Annemarie'
    # The model saw field labels only, never the values in the draft.
    seen = json.dumps([p for n, p in assistant.inputs if n == 'form_values'][1:], ensure_ascii=False)
    assert 'Maria' not in seen and '1940' not in seen and 'Muster' not in seen


def test_documents_uploaded_in_the_chat_session_are_proposed(knowledge):
    session = 'demo-session-form-context-04'
    upload = knowledge.upload_document(session, 'entlassungsbrief.pdf', 'application/pdf', pdf_with(LETTER.split('\n')), None)
    assert upload['extraction_status'] == 'ready'
    # No account: only the chat session's own upload exists.
    chat, store, assistant = chat_for(knowledge, [{'form_id': 'sv_reha_kur_antrag'}],
                                      SimpleNamespace(executor=LibraryRuntime(knowledge)))
    first = run(chat.start(session, None, 'Bitte füll mir den Reha-Antrag aus', None))
    assert first.rueckfrage.optionen[0] == FROM_DOCUMENTS
    proposed = run(chat.continue_flow(session, None, store.flow, FROM_DOCUMENTS, None))
    assert 'aus Ihren Unterlagen vorgeschlagen' in proposed.antwort and 'Vorname: Maria' in proposed.antwort
    assert proposed.formular['zu_bestaetigen'] == 4 and proposed.vorschlaege == [CONFIRM]
    assert 'Eingetragen' not in proposed.antwort  # proposals only, until the person confirms

    # Another session never sees this upload.
    other, other_store, _ = chat_for(knowledge, [{'form_id': 'sv_reha_kur_antrag'}])
    assert run(other.start('demo-session-form-context-05', None, 'Bitte füll mir den Reha-Antrag aus', None)) \
        .rueckfrage.optionen == ['Ich schreibe die Angaben hier']


def test_documents_requested_without_usable_documents_are_explained(knowledge):
    session = 'demo-session-form-context-06'
    chat, store, _ = chat_for(knowledge, [{'form_id': 'sv_reha_kur_antrag'}])
    run(chat.start(session, None, 'Bitte füll mir den Reha-Antrag aus', None))
    none = run(chat.continue_flow(session, None, store.flow, FROM_DOCUMENTS, None))
    assert 'Ich finde kein fertig verarbeitetes Dokument' in none.antwort and none.formular['ausgefuellt'] == 0

    # A ready document without matching facts: say so instead of an empty draft without comment.
    session = 'demo-session-form-context-07'
    knowledge.upload_document(session, 'notiz.pdf', 'application/pdf', pdf_with(['Einkaufsliste', 'Brot und Milch']), None)
    chat, store, _ = chat_for(knowledge, [{'form_id': 'sv_reha_kur_antrag'}])
    run(chat.start(session, None, 'Bitte füll mir den Reha-Antrag aus', None))
    empty = run(chat.continue_flow(session, None, store.flow, FROM_DOCUMENTS, None))
    assert 'In Ihrem Dokument habe ich keine Angaben gefunden' in empty.antwort
