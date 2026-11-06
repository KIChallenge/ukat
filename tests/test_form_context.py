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
from backend.form_chat import CONFIRM, FROM_DOCUMENTS, FormChat, is_confirm, names_form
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
    assert done.formular['vollstaendig'] is True and store.flow is None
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
    assert 'Vorname: Maria' not in corrected.antwort and 'Familienname: Muster' in corrected.antwort
    assert 'Eingetragen: Vorname' in corrected.antwort
