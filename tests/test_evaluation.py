import pytest

from backend.evaluate import TestQuestion, load_questions, run_evaluation
from tests.test_tools import store_with_sources


def test_quote_requires_correct_file_and_page(tmp_path):
    store = store_with_sources(tmp_path)
    cases = [TestQuestion(id='ok', frage='Rehabilitation', quelle='reha.pdf', seite=1),
             TestQuestion(id='wrong', frage='Rehabilitation', quelle='reha.pdf', seite=99)]
    report = run_evaluation(store, cases, top_k=5)
    assert report['gesamt'] == 2
    assert report['treffer'] == 1
    assert report['trefferquote'] == 0.5
    assert report['ergebnisse'][1]['gefunden'] is False


def test_empty_or_invalid_questions_do_not_produce_a_success_rate(tmp_path):
    path = tmp_path / 'fragen.yaml'
    path.write_text('[]')
    with pytest.raises(ValueError):
        load_questions(path)
    path.write_text('- id: x\n  frage: Rehabilitation\n  quelle: reha.pdf\n  seite: 0\n')
    with pytest.raises(ValueError):
        load_questions(path)
    with pytest.raises(ValueError):
        run_evaluation(store_with_sources(tmp_path), [])
