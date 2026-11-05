from sv_knowledge.sparse import Analyzer, build_vocabulary, document_vector, query_vector, stem, term_id


def test_stemming_folds_umlauts_and_inflection():
    assert stem("gebühren") == stem("gebühr") or stem("gebühren").startswith("gebuhr")
    assert "ü" not in stem("rezeptgebühr")


def test_compound_split_uses_corpus_vocabulary():
    vocab = build_vocabulary(["Rezeptgebühren und Befreiung"] * 3 + ["Pflege Geld"] * 3)
    a = Analyzer(vocab)
    assert a.split_compound("rezeptgebührenbefreiung") == ["rezeptgebühren", "befreiung"]
    assert a.split_compound("pflegegeld") == ["pflege", "geld"]
    assert a.split_compound("befreiung") == []  # shorter than the compound threshold
    terms = a.terms("Rezeptgebührenbefreiung beantragen")
    assert stem("befreiung") in terms and stem("rezeptgebühren") in terms


def test_stopwords_and_vectors():
    a = Analyzer()
    assert a.terms("und der die das") == []
    ids, weights = document_vector(a.terms("Pflegegeld Pflegegeld Antrag"), avgdl=3.0)
    assert ids == sorted(ids) and all(w > 0 for w in weights) and len(ids) == 2
    qids, qweights = query_vector(["antrag", "antrag"])
    assert qids == [term_id("antrag")] and qweights == [1.0]
