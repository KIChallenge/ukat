"""Recognising a request to explain an own document, and the medical limits around it."""
import pytest

from backend import document_explanation as de
from backend.language import medical, treatment_decision

EXPLAIN = [
    ('kannst du mir helfen bei einem befund den ich bekommen hab, ich verstehe den nicht ganz was da drinnen steht',
     False, False),
    ('Was bedeutet mein Befund?', False, False),
    ('Erklär mir bitte meinen Laborbefund', False, False),
    ('Was steht in dem Brief?', False, False),
    ('Can you explain my report in simple words?', False, False),
    ('Was heißt das?', True, False),
    ('kannst du ihn mir einfach kurz erklären', False, True),
]
NOT_EXPLAIN = [
    ('kannst du ihn mir einfach kurz erklären', False, False),
    ('Soll ich laut meinem Befund das Medikament absetzen?', True, False),
    ('Erklär mir, welche Dokumente ich für Pflegegeld brauche', False, False),
    ('Was bedeutet Pflegegeld?', False, True),
    ('Welche Unterlagen brauche ich für die Reha?', True, False),
    ('Wie beantrage ich eine Kur?', True, False),
    # Assessing a value or risk stays the fixed medical reply (safety.MEDICAL_BOUNDARY), even with a document.
    ('Ist mein Befund schlimm?', True, False),
    ('Erklär mir meinen Befund, ist der Wert gefährlich?', True, False),
]


@pytest.mark.parametrize('message,attached,follow_up', EXPLAIN)
def test_explanation_requests(message, attached, follow_up):
    assert de.wants_explanation(message, attached=attached, follow_up=follow_up)


@pytest.mark.parametrize('message,attached,follow_up', NOT_EXPLAIN)
def test_not_explanation_requests(message, attached, follow_up):
    assert not de.wants_explanation(message, attached=attached, follow_up=follow_up)


@pytest.mark.parametrize('message', ['Was bedeutet mein Befund?', 'What does my blood test result mean?',
                                     'Tahlil sonucum ne anlama geliyor?', 'Šta znači moj nalaz?',
                                     'Що означає мій аналіз?', 'ماذا يعني تحليل الدم؟'])
def test_meaning_of_a_finding_is_medical_but_no_decision(message):
    assert medical(message) is not None
    assert not treatment_decision(message)


@pytest.mark.parametrize('message', ['Soll ich das Metformin absetzen?', 'Should I stop taking my blood thinners?',
                                     'Welche Diagnose habe ich?'])
def test_decisions_stay_decisions(message):
    assert treatment_decision(message)


def test_choice_order():
    docs = {'uebersicht': [{'id': 'doc_a', 'art': 'Laborbefund'}, {'id': 'doc_b', 'art': 'Bildgebungsbefund'}]}
    assert de.choose('erklär', ['doc_b', 'doc_x'], [], docs) == ['doc_b']
    history = [{'antwort': {'erklaerte_dokumente': [{'id': 'doc_b'}]}}]
    assert de.choose('erklär ihn kürzer', [], history, docs) == ['doc_b']
    assert de.choose('Erklär mir das Röntgen', [], [], docs) == ['doc_b']
    assert de.choose('Erklär mir das Dokument', [], [], docs) == ['doc_a']
    assert de.request('Erklär mir den Befund', [], [], None) == []


def test_prompt_limits_and_language():
    body = de.body('m', 'Erklär', [{'art': 'Laborbefund', 'seiten': ['HbA1c 7,1 % (erhöht)'], 'id': 'doc_a'}],
                   sprache='uk', leichte_sprache=True)
    system, user = body['messages'][0]['content'], body['messages'][1]['content']
    assert 'keine Therapie- oder Medikamentenempfehlung' in system and 'Ukrainisch' in system
    assert 'Leichter Sprache' in system and 'doc_a' not in user and 'HbA1c' in user
