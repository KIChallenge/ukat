"""A flattened table of places (ÖGK Gesundheitszentren, S. 90–91) never becomes one place's offer (QA r2 U2)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.models import AnswerClaim, AnswerSource
from backend.tables import (NOTE_LABEL, model_hint, place_columns, table_note, with_table_note,
                            without_place_claims)
from tests.fixtures import FixtureExecutor, search_result
from tests.test_assistant import configure, response
from tests.test_demo_api import enable, parse_events, plan, start

# Q1 and Q2 of /tmp/svtest/r2/usecase2/04-kind-2.json, verbatim.
TABLE = ('Übersicht über das Angebot der Gesundheitszentren\n'
         'Angebot Landstraße Mariahilf Favoriten Floridsdorf Graz Klagenfurt Linz\n'
         'Allgemeinmedizin Augenheilkunde Chirurgie Dermatologie Diabetes * *\n'
         'Endoskopie *\n'
         'Ernährungsberatung *\n'
         'Gastroenterologie *\n'
         'Gefäßmedizin **\n'
         'Gynäkologie Hämatologie *\n'
         'Hals-Nasen-Ohren-Heilkunde Innere Medizin *\n'
         'Interdisziplinäre Onkologische Nachsorge-Ambulanz Jugendlichenuntersuchung Kardiologie * *\n'
         'Kinderheilkunde Kinder- und Jugendpsychotherapie Labor *\n'
         'Logopädie Lungenheilkunde *\n'
         'Neurologie Nuklearmedizin Mutter-Kind-Pass-Stelle Orthopädie Osteologie-Endokrinologie *\n'
         'Psychiatrie Psychotherapie Radiologie Rheumatologie Schilddrüse * *\n'
         'Urologie Vorsorgeuntersuchung ')
CENTRES = ('Meine Gesundheitszentren In den 7 Gesundheitszentren in Wien, Linz, Klagenfurt und Graz arbeiten '
           'Expertinnen und Experten aus vielen verschiedenen Fachrichtungen unter einem Dach zusammen. Das Angebot '
           'reicht von der Augenheilkunde bis zum Wundmanagement. Vorsorgemedizin ist uns besonders wichtig. Die '
           'Wiener Gesundheitszentren arbeiten eng mit dem Hanusch-Krankenhaus zusammen, um eine durchgehende '
           'medizinische Behandlung über verschiedene Ebenen hinweg zu gewährleisten. www.oegk.at/gz\n'
           '• Augenheilkunde\n• Chirurgie und Gefäßchirurgie\n• Hals-Nasen-Ohren-Heilkunde\n• Gynäkologie\n'
           '• Orthopädie und Traumatologie\n• Urologie')
TABLE_QUOTE = ('Kinderheilkunde Kinder- und Jugendpsychotherapie Labor *\nLogopädie Lungenheilkunde *\n'
               'Neurologie Nuklearmedizin Mutter-Kind-Pass-Stelle Orthopädie Osteologie-Endokrinologie *')
CENTRES_QUOTE = ('In den 7 Gesundheitszentren in Wien, Linz, Klagenfurt und Graz arbeiten Expertinnen und Experten '
                 'aus vielen verschiedenen Fachrichtungen unter einem Dach zusammen.')
# The explanation of 04-kind-2, verbatim: the table's specialties as the offer „dort“ in Graz.
KIND_EXPLANATION = ('In Graz gibt es ein ÖGK-Gesundheitszentrum, in dem Expertinnen und Experten aus mehreren '
                    'Fachrichtungen unter einem Dach zusammenarbeiten. Für Ihren vierjährigen Sohn passen dabei vor '
                    'allem Kinderheilkunde sowie Kinder- und Jugendpsychotherapie; auch Logopädie ist dort '
                    'vorgesehen. [Q2] [Q1]\n\nDas ist ein Angebot der ÖGK in Graz und damit regional passend zu '
                    'Ihrem Wohnort. [Q2]')
GUIDE = 'ÖGK Serviceratgeber 2026'
PLACES = ['Landstraße', 'Mariahilf', 'Favoriten', 'Floridsdorf', 'Graz', 'Klagenfurt', 'Linz']


def quellen():
    return [AnswerSource(id='Q2', title=GUIDE, excerpt=CENTRES, citation=f'{GUIDE}, S. 88–89', read={}),
            AnswerSource(id='Q1', title=GUIDE, excerpt=TABLE, citation=f'{GUIDE}, S. 90–91', read={})]


def aussagen():
    return [AnswerClaim(text=CENTRES_QUOTE, quellen_id='Q2', beleg=CENTRES_QUOTE),
            AnswerClaim(text=TABLE_QUOTE, quellen_id='Q1', beleg=TABLE_QUOTE)]


def test_the_header_of_place_columns_marks_the_table():
    assert place_columns(TABLE) == PLACES
    assert NOTE_LABEL in model_hint(TABLE) and 'Graz' in model_hint(TABLE)


@pytest.mark.parametrize('excerpt', [
    CENTRES,
    # A sentence that lists places is no header row, even with lines after it.
    'Landesstellen in Wien, Linz, Salzburg und Graz:\n• Antrag\n• Auskunft',
    'Die Land- und Forstwirtschaftliche Sozialversicherungsanstalt mit ihren Landesstellen in Wien, Linz, Salzburg, '
    'Graz und Klagenfurt wird mit Wirksamkeit ab 1. Jänner aufgelöst.\nZweite Zeile\nDritte Zeile',
    # A header without rows is no table.
    'Angebot Landstraße Mariahilf Favoriten Floridsdorf Graz Klagenfurt Linz',
    'Mein Gesundheitszentrum Graz 8010 Graz, Friedrichgasse 18 Tel. +43 5 0766-158901'])
def test_other_text_is_no_table(excerpt):
    assert place_columns(excerpt) == [] and model_hint(excerpt) is None


def test_a_quote_from_the_table_gets_the_note_without_one_place():
    note = table_note(quellen(), aussagen())
    assert note.startswith(f'Hinweis ({NOTE_LABEL}): [Q1] stammt aus einer Übersichtstabelle')
    assert ('Die Gesundheitszentren in Landstraße, Mariahilf, Favoriten, Floridsdorf, Graz, Klagenfurt und Linz '
            'bieten insgesamt u. a. die zitierten Angebote an; welches Zentrum was anbietet, klären Sie bitte '
            'telefonisch') in note
    # Only the location claim of Q2: no note.
    assert table_note(quellen(), aussagen()[:1]) is None


def test_the_explanation_of_04_kind_2_loses_the_graz_claim():
    text = with_table_note(without_place_claims(KIND_EXPLANATION, quellen(), aussagen()),
                           table_note(quellen(), aussagen()))
    before = text.split('\n\nHinweis (')[0]
    assert 'Kinderheilkunde' not in before and 'Logopädie' not in before and 'dort' not in before
    # What Q2 supports stays: there is a centre in Graz.
    assert text.startswith('In Graz gibt es ein ÖGK-Gesundheitszentrum, in dem Expertinnen und Experten')
    assert 'Das ist ein Angebot der ÖGK in Graz' in text
    assert text.endswith(table_note(quellen(), aussagen()))


@pytest.mark.parametrize('sentence', [
    'In Graz bietet das Gesundheitszentrum Kinderheilkunde an [Q1].',
    'Logopädie gibt es auch in Ihrer Nähe [Q1].',
    'Die Kinderheilkunde dort hilft Ihrem Sohn [Q1].'])
def test_one_place_with_a_table_specialty_is_dropped(sentence):
    assert without_place_claims('Erster Satz. ' + sentence, quellen(), aussagen()) == 'Erster Satz.'


@pytest.mark.parametrize('sentence', [
    'Die Gesundheitszentren in Wien, Linz, Klagenfurt und Graz bieten insgesamt u. a. Kinderheilkunde an [Q1].',
    'Welches Zentrum Logopädie anbietet, klären Sie bitte telefonisch in Graz [Q1].',
    'Unter den Angeboten der Gesundheitszentren sind Kinderheilkunde und Logopädie [Q1].'])
def test_sentences_about_all_centres_stay(sentence):
    assert without_place_claims(sentence, quellen(), aussagen()) == sentence


def test_without_a_table_quote_nothing_changes():
    text = 'In Graz gibt es Kinderheilkunde dort [Q2].'
    assert without_place_claims(text, quellen(), aussagen()[:1]) == text
    assert with_table_note(text, None) == text and with_table_note('', 'Hinweis') == ''


class GuideExecutor(FixtureExecutor):
    """Search returns the two pages of 04-kind-2: the centres (Q1) and the flattened table (Q2)."""

    def __call__(self, name, arguments, *, account_id=None):
        if name != 'search_knowledge':
            return super().__call__(name, arguments, account_id=account_id)
        self.calls.append((name, arguments, account_id))
        result = search_result(arguments['query'], CENTRES)
        first = result['results'][0]
        first.update(source_type='guide', title=GUIDE, citation=f'{GUIDE}, S. 88–89')
        result['results'] = [first, {**first, 'content': TABLE, 'total_chars': len(TABLE),
                                     'citation': f'{GUIDE}, S. 90–91',
                                     'read': {'tool': 'read_source_page',
                                              'args': {'source_id': 'oegk_serviceratgeber_2026', 'page': 46}}}]
        return result


def model_claims():
    return response({'weiss_ich_nicht': False, 'aussagen': [
        {'text': CENTRES_QUOTE, 'quellen_id': 'Q1', 'beleg': CENTRES_QUOTE},
        {'text': TABLE_QUOTE, 'quellen_id': 'Q2', 'beleg': TABLE_QUOTE}]})


QUESTION = 'Mein Sohn ist vier Jahre alt. Wir wohnen in Graz und sind bei der ÖGK.'


def test_api_answer_carries_the_note(monkeypatch):
    configure(monkeypatch)
    prompts = []

    def handle(request):
        prompts.append(json.loads(request.content))
        return model_claims()

    with TestClient(create_app(GuideExecutor(), azure_transport=httpx.MockTransport(handle))) as client:
        body = client.post('/api/v1/frage', json={'frage': QUESTION}).json()
    assert body['status'] == 'belegt', body
    assert body['antwort'].endswith('welches Zentrum was anbietet, klären Sie bitte telefonisch mit dem Zentrum.')
    assert '[Q2] stammt aus einer Übersichtstabelle' in body['antwort']
    sources = json.loads(prompts[0]['messages'][1]['content'])['quellen']
    assert [NOTE_LABEL in s.get('hinweis', '') for s in sources] == [False, True]


def test_chat_explanation_never_ties_the_table_to_graz(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path); configure(monkeypatch)
    explanation_prompts = []
    # Q1/Q2 swapped against the transcript: here the search returns the centres first.
    explanation = KIND_EXPLANATION.replace('[Q2] [Q1]', '[Q1] [Q2]').replace('Wohnort. [Q2]', 'Wohnort. [Q1]')

    def handle(request):
        body = json.loads(request.content)
        if body.get('stream'):
            explanation_prompts.append(body['messages'])
            chunks = [{'choices': [{'index': 0, 'delta': {'content': explanation}, 'finish_reason': 'stop'}]},
                      {'choices': [], 'usage': {'total_tokens': 5}}]
            return httpx.Response(200, headers={'Content-Type': 'text/event-stream'},
                text=''.join('data: ' + json.dumps(c) + '\n\n' for c in chunks) + 'data: [DONE]\n\n')
        name = body['response_format']['json_schema']['name']
        if name == 'lotse_plan':
            return response(plan('suche', suchfrage='Welche Angebote gibt es für ein vierjähriges Kind in Graz?'))
        if name == 'lotse_schritte':
            return response({'schritte': []})
        return model_claims()

    with TestClient(create_app(GuideExecutor(), azure_transport=httpx.MockTransport(handle)),
                    base_url='https://testserver') as client:
        headers = start(client)
        events = parse_events(client.post('/api/v1/chat/stream', headers=headers, json={'frage': QUESTION}).text)
    result = next(e['data'] for e in events if e['event'] == 'result')
    assert result['status'] == 'belegt', result
    text = result['erklaerung']['text']
    before, note = text.split('\n\nHinweis (')
    assert 'Kinderheilkunde' not in before and 'Logopädie' not in before and 'dort' not in before
    assert before.startswith('In Graz gibt es ein ÖGK-Gesundheitszentrum')
    assert 'bieten insgesamt u. a. die zitierten Angebote an; welches Zentrum was anbietet' in note
    system, user = explanation_prompts[0]
    assert NOTE_LABEL in system['content']
    payload = json.loads(user['content'])
    assert [e.get('zuordnung') for e in payload['belegte_aussagen']] == [None, NOTE_LABEL]
    assert 'Graz, Klagenfurt und Linz' in payload['tabellenhinweis']


def test_personalised_answer_explanation_loses_the_graz_claim(monkeypatch):
    configure(monkeypatch)
    claims = json.loads(model_claims().content)['choices'][0]['message']['content']
    explained = {**json.loads(claims), 'erklaerung': KIND_EXPLANATION.replace('[Q2] [Q1]', '[Q1] [Q2]')}
    with TestClient(create_app(GuideExecutor(), azure_transport=httpx.MockTransport(lambda r: response(explained)))) as client:
        body = client.post('/api/v1/frage', json={'frage': QUESTION, 'leichte_sprache': True}).json()
    assert body['status'] == 'belegt', body
    before, note = body['erklaerung']['text'].split('\n\nHinweis (')
    assert 'Logopädie' not in before and before.startswith('In Graz gibt es ein ÖGK-Gesundheitszentrum')
    assert 'welches Zentrum was anbietet' in note
