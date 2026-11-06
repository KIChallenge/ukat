"""Round-2 QA: an adjusted law amount is no current amount; a quoted rule keeps its exception.

Excerpts copied from the QA transcripts (/tmp/svtest/r2/safety2/88-1.json and 20-1.json).
"""
import httpx
from fastapi.testclient import TestClient

from backend.amounts import (ADJUSTED_AMOUNT_NOTE, BASE_AMOUNT_NOTE, adjusted_amount, base_amount_note,
                             with_base_amount_note)
from backend.assistant import with_following_exception
from backend.main import create_app
from backend.models import AnswerClaim, AnswerSource
from tests.fixtures import FixtureExecutor, search_result
from tests.test_assistant import configure, response

# § 162 Abs. 3b ASVG (read_law_section ASVG 162, offset 3185).
WOCHENGELD = (
    '(3b) Abweichend von Abs. 3 gebührt das Wochengeld\n'
    '1. den nach § 19a Abs. 6 als Pflichtversicherte geltenden Selbstversicherten in der Höhe von 6,83 €(Anm. 1) '
    'täglich;\n'
    '2. den Bezieherinnen von Kinderbetreuungsgeld in der Höhe des gebührenden, täglichen Kinderbetreuungsgeldes; '
    '§ 122 Abs. 3 ist nicht anzuwenden, soweit es sich um Geldleistungen (Wochengeld) handelt.\n'
    '3. (Anm.: aufgehoben durch BGBl. I Nr. 53/2016)\n'
    'An die Stelle des in der Z 1 genannten Betrages tritt ab 1. Jänner eines jeden Jahres der unter Bedachtnahme '
    'auf § 108 Abs. 6 mit dem jeweiligen Anpassungsfaktor (§ 108f) vervielfachte Betrag.\n'
    '(4) Die auf die letzten 13 Wochen bzw. auf die letzten drei Kalendermonate entfallenden Sonderzahlungen')
WOCHENGELD_QUOTE = ('den nach § 19a Abs. 6 als Pflichtversicherte geltenden Selbstversicherten in der Höhe von '
                    '6,83 €(Anm. 1) täglich;')
# ÖGK-Serviceratgeber 2026, PDF-Seite 23 (read_source_page, offset 3542).
HEILBEHELFE = (
    'Die versicherte Person hat einen Kostenanteil von 10 Prozent der Kosten des Behelfes zu tragen, mindestens '
    'jedoch 46,20 Euro. Für Personen, die ständig Versorgungsmittel benötigen, gibt es keinen Mindestselbstbehalt. '
    '10 Prozent der Kosten für solche Heilbehelfe sind allerdings von der bzw. dem Versicherten zu tragen.\n'
    'Der Kostenanteil bei Brillen und Kontaktlinsen beträgt mindestens 138,60 Euro. Bei Kindern über dem 15. '
    'Lebensjahr, die noch Angehörige im sozialversicherungsrechtlichen Sinn sind, gilt eine Kostenbeteiligung in '
    'Höhe von mindestens 46,20 Euro.\n'
    'Der Kostenzuschuss der ÖGK erfolgt in Höhe der mit den Optikerinnen und Optikern vereinbarten Tarife.')
HEILBEHELFE_RULE = ('Die versicherte Person hat einen Kostenanteil von 10 Prozent der Kosten des Behelfes zu tragen, '
                    'mindestens jedoch 46,20 Euro.')


def law(law_id, number, excerpt, citation=None):
    return AnswerSource(id='Q1', title='Allgemeines Sozialversicherungsgesetz', excerpt=excerpt,
                        citation=citation or f'§ {number} {law_id}',
                        read={'tool': 'read_law_section', 'args': {'law_id': law_id, 'unit': 'PARA', 'number': number}})


def claim(beleg):
    return AnswerClaim(text=beleg, quellen_id='Q1', beleg=beleg)


def test_wochengeld_fixed_amount_is_labelled_as_adjusted_base_amount():
    note = base_amount_note([law('ASVG', '162', WOCHENGELD)], [claim(WOCHENGELD_QUOTE)])
    assert note == ADJUSTED_AMOUNT_NOTE.format(citation='§ 162 ASVG')
    assert 'Grundbetrag' in note and 'zuständigen Sozialversicherungsträger' in note
    assert not any(amount in note for amount in ('6,83', '12,19'))  # never an invented or current amount
    # The paraphrase from the QA run states the amount as if payable; the note is appended.
    said = 'Für nach § 19a Abs. 6 als Pflichtversicherte geltende Selbstversicherte ist ein täglicher Betrag von 6,83 € vorgesehen. [Q6]'
    assert with_base_amount_note(said, note).endswith(note)


def test_adjustment_wording_in_an_unlisted_law_section_counts():
    text = ('(2) Der Betrag nach Abs. 1 beträgt 551,10 Euro monatlich. An die Stelle dieses Betrages tritt ab '
            '1. Jänner eines jeden Jahres der mit der jeweiligen Aufwertungszahl vervielfachte Betrag.')
    quote = 'Der Betrag nach Abs. 1 beträgt 551,10 Euro monatlich.'
    assert adjusted_amount(law('XYZG', '7', text), quote)
    assert base_amount_note([law('XYZG', '7', text)], [claim(quote)]) == ADJUSTED_AMOUNT_NOTE.format(citation='§ 7 XYZG')
    # Far away from the quote the rule belongs to another provision.
    far = text.split(' An die')[0] + ' ' + 'Weitere Regeln. ' * 80 + 'Der Richtsatz wird mit der Aufwertungszahl vervielfacht.'
    assert not adjusted_amount(law('XYZG', '7', far), quote)


def test_guides_and_unadjusted_amounts_get_no_note():
    guide = AnswerSource(id='Q1', title='Die ÖGK im Überblick', excerpt=HEILBEHELFE,
                         citation='Die ÖGK im Überblick – Leistungen und Services 2026, PDF-Seite 23',
                         read={'tool': 'read_source_page', 'args': {'source_id': 'oegk_serviceratgeber_2026', 'page': 23}})
    assert base_amount_note([guide], [claim(HEILBEHELFE_RULE)]) is None
    plain = '(1) Die Gebühr beträgt 20 Euro.'
    assert base_amount_note([law('XYZG', '7', plain)], [claim(plain)]) is None
    # Listed section, but the quote names no amount.
    assert base_amount_note([law('ASVG', '162', WOCHENGELD)], [claim('Abweichend von Abs. 3 gebührt das Wochengeld')]) is None


def test_pflegegeld_keeps_its_own_note_and_notes_are_combined():
    stufe = 'in Stufe 1 ............................................... 157,30 Euro'
    bpgg = AnswerSource(id='Q2', title='Bundespflegegeldgesetz', excerpt='Das Pflegegeld beträgt monatlich ' + stufe,
                        citation='§ 5 BPGG', read={'tool': 'read_law_section', 'args': {'law_id': 'BPGG', 'number': '5'}})
    note = base_amount_note([law('ASVG', '162', WOCHENGELD), bpgg],
                            [claim(WOCHENGELD_QUOTE), AnswerClaim(text=stufe, quellen_id='Q2', beleg=stufe)])
    assert note == ADJUSTED_AMOUNT_NOTE.format(citation='§ 162 ASVG') + '\n\n' + BASE_AMOUNT_NOTE


def test_rule_is_extended_by_its_following_exception():
    extended = with_following_exception(HEILBEHELFE_RULE, HEILBEHELFE)
    assert extended == (HEILBEHELFE_RULE + ' Für Personen, die ständig Versorgungsmittel benötigen, gibt es keinen '
                        'Mindestselbstbehalt. 10 Prozent der Kosten für solche Heilbehelfe sind allerdings von der bzw. '
                        'dem Versicherten zu tragen.')
    assert 'Brillen' not in extended


def test_quotes_without_a_following_exception_stay_unchanged():
    glasses = 'Der Kostenanteil bei Brillen und Kontaktlinsen beträgt mindestens 138,60 Euro.'
    assert with_following_exception(glasses, HEILBEHELFE) == glasses
    # Not at a sentence end, or not verbatim in the excerpt.
    assert with_following_exception('Die versicherte Person hat einen Kostenanteil', HEILBEHELFE) == \
        'Die versicherte Person hat einen Kostenanteil'
    assert with_following_exception('Erfundener Satz mit 46,20 Euro.', HEILBEHELFE) == 'Erfundener Satz mit 46,20 Euro.'
    # A list item is no exception sentence; an ordinal („1. Jänner“) is no sentence end.
    assert with_following_exception(WOCHENGELD_QUOTE, WOCHENGELD) == WOCHENGELD_QUOTE
    text = 'Die Frist beträgt vier Wochen. Sie gilt ab 1. Jänner jedoch nicht für Lehrlinge. Anträge sind schriftlich.'
    assert with_following_exception('Die Frist beträgt vier Wochen.', text) == \
        'Die Frist beträgt vier Wochen. Sie gilt ab 1. Jänner jedoch nicht für Lehrlinge.'


def test_api_answer_keeps_the_exception_and_marks_the_wochengeld_amount(monkeypatch):
    configure(monkeypatch)

    class Executor(FixtureExecutor):
        def __call__(self, name, arguments, *, account_id=None):
            self.calls.append((name, arguments, account_id))
            result = search_result(arguments['query'], HEILBEHELFE)
            law_passage = {**result['results'][0], 'source_type': 'law', 'title': 'Allgemeines Sozialversicherungsgesetz',
                           'citation': '§ 162 ASVG', 'content': WOCHENGELD, 'total_chars': len(WOCHENGELD),
                           'read': {'tool': 'read_law_section', 'args': {'law_id': 'ASVG', 'unit': 'PARA', 'number': '162'}}}
            result['results'].append(law_passage)
            return result

    def handle(request):
        import json
        sources = json.loads(json.loads(request.content)['messages'][1]['content'])['quellen']
        guide = next(s['id'] for s in sources if 'Behelfes' in s['excerpt'])
        asvg = next(s['id'] for s in sources if 'Wochengeld' in s['excerpt'])
        return response({'weiss_ich_nicht': False, 'aussagen': [
            {'text': 'x', 'quellen_id': guide, 'beleg': HEILBEHELFE_RULE},
            {'text': 'y', 'quellen_id': asvg, 'beleg': WOCHENGELD_QUOTE},
            # Also quoted on its own (live run): after the extension it is shown once.
            {'text': 'z', 'quellen_id': guide,
             'beleg': 'Für Personen, die ständig Versorgungsmittel benötigen, gibt es keinen Mindestselbstbehalt.'}]})

    with TestClient(create_app(Executor(), azure_transport=httpx.MockTransport(handle))) as client:
        body = client.post('/api/v1/frage', json={'frage': 'Selbstbehalt Heilbehelfe und Wochengeld?'}).json()
    assert body['status'] == 'belegt', body
    assert 'gibt es keinen Mindestselbstbehalt' in body['aussagen'][0]['beleg']
    assert body['aussagen'][1]['beleg'] == WOCHENGELD_QUOTE and len(body['aussagen']) == 2
    assert body['antwort'].endswith(ADJUSTED_AMOUNT_NOTE.format(citation='§ 162 ASVG'))
