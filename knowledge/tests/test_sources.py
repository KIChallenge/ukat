from pathlib import Path

from sv_knowledge.chunking import MAX_CHARS, chunk_unit, embedding_text
from sv_knowledge.classify import insurers_for, region_for, tier_for
from sv_knowledge.model import Unit
from sv_knowledge.sources import eko, laws, pdfs

LAW_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sozdok dokid="TESTG=PARA=4=1=2020-01-01=2021-01-01"><rvo>
<metadaten gldart="PARA" gldnr="4" ikra="2021-01-01" abkrvo="TESTG" titrvo="Testgesetz" dokart="BG" berkz="PFLEGE; AN; ">
<puborgane><puborgan puborg="BGBl." gldpuborg="I" nrpuborg="12" jahrgang="2020"/></puborgane></metadaten>
<nutzdaten><abschnitt>
<ueberschrift level="3">Anspruchsvoraussetzungen </ueberschrift>
<absatz typ="abs"><gldsym>§ 4.</gldsym> (1) Das Geld gebührt, wenn der Bedarf<nbsp/>mindestens sechs Monate dauert (<rvolink gldart="PARA" gldnr="3" abkrvo="TESTG">§ 3</rvolink>).</absatz>
<liste><ziffernliste><listelem><symbol>1.</symbol>erstens <rvolink gldart="PARA" gldnr="133" abkrvo="ASVG">§ 133 ASVG</rvolink></listelem>
<listelem><symbol>2.</symbol>zweitens</listelem></ziffernliste></liste>
<table><tr><td>Stufe 1</td><td>65 Stunden</td></tr></table>
</abschnitt></nutzdaten><layoutdaten>ignored</layoutdaten></rvo></sozdok>
"""


def test_law_parsing(tmp_path: Path):
    path = tmp_path / "TESTG=PARA=4=1=2020-01-01=2021-01-01.xml"
    path.write_text(LAW_XML, encoding="utf-8")
    unit, refs, meta = laws.parse_file(path)
    assert unit.unit_key == "law:TESTG:PARA:4"
    assert unit.citation == "§ 4 TESTG"
    assert unit.heading == "Anspruchsvoraussetzungen"
    assert unit.in_force_from == "2021-01-01"
    assert unit.published_in == "BGBl. I Nr. 12/2020"
    assert unit.topics == ["PFLEGE", "AN"]
    assert "Bedarf mindestens sechs Monate" in unit.text
    assert "1. erstens § 133 ASVG" in unit.text
    assert "Stufe 1 | 65 Stunden" in unit.text
    assert "ignored" not in unit.text
    for s, e in unit.blocks:  # blocks are exact, non-empty spans of the unit text
        assert unit.text[s:e].strip() == unit.text[s:e] and e > s
    assert {(r.target_law_id, r.target_number) for r in refs} == {("TESTG", "3"), ("ASVG", "133")}
    assert meta["tier"] == "context"  # unknown BG law → context by document type


def test_law_list_closing_text_keeps_order_inline_tails_and_excludes_layout(tmp_path: Path):
    path = tmp_path / "TESTG=PARA=1=1=2020-01-01=2021-01-01.xml"
    path.write_text('''<sozdok><rvo><metadaten abkrvo="TESTG" dokart="BG"/>
<nutzdaten><abschnitt><absatz><gldsym>§ 1.</gldsym>Einleitung:</absatz>
<liste><aufzaehlung><listelem><symbol>1.</symbol>erste Voraussetzung</listelem></aufzaehlung>
<aufzaehlung><listelem><symbol>a)</symbol>Unterpunkt</listelem></aufzaehlung>
<schlussteil>Nachsatz gemäß <rvolink gldart="PARA" gldnr="3" abkrvo="TESTG">§ 3</rvolink> gilt<nbsp/>weiter <gdash/> und <layoutdaten>LAYOUT NICHT ÜBERNEHMEN</layoutdaten>bleibt erhalten, oder</schlussteil>
<aufzaehlung><listelem><symbol>2.</symbol>zweite Voraussetzung</listelem></aufzaehlung>
<schlussteil>abschließende Rechtsfolge.</schlussteil></liste>
<absatz>Danach folgt der nächste Absatz.</absatz></abschnitt></nutzdaten>
<layoutdaten>WEITERES LAYOUT</layoutdaten></rvo></sozdok>''', encoding="utf-8")
    unit, refs, _ = laws.parse_file(path)
    expected = [
        "§ 1. Einleitung:",
        "1. erste Voraussetzung",
        "a) Unterpunkt",
        "Nachsatz gemäß § 3 gilt weiter – und bleibt erhalten, oder",
        "2. zweite Voraussetzung",
        "abschließende Rechtsfolge.",
        "Danach folgt der nächste Absatz.",
    ]
    assert unit.text == "\n".join(expected)
    assert [unit.text[start:end] for start, end in unit.blocks] == expected
    assert [(reference.target_law_id, reference.target_number) for reference in refs] == [("TESTG", "3")]


def test_natural_sort_and_citations():
    assert laws.natural_key("2") < laws.natural_key("2a") < laws.natural_key("10")
    assert laws.citation_for("ART", "II", "Nov") == "Art. II Nov"
    assert laws.citation_for("OTHER", "INH-1", "ASVG") == "ASVG INH-1"
    assert laws.citation_for("OTHER", "KEIN-0", "Richtlinie des BMSG zu § 21a BPGG") == "Richtlinie des BMSG zu § 21a BPGG"


def test_chunks_are_exact_substrings_within_bounds():
    paras = [("Absatz %d. " % i) + "Wort " * (40 + i * 7) for i in range(30)]
    paras.append("Satz eins. " * 400)  # one oversized block
    text, blocks, pos = "", [], 0
    for p in paras:
        p = p.strip()
        if text:
            text += "\n"
            pos += 1
        blocks.append((pos, pos + len(p)))
        text += p
        pos += len(p)
    unit = Unit("law:X:PARA:1", "law", "X", "PARA", "1", "§ 1 X", "X-Gesetz", text, blocks)
    chunks = chunk_unit(unit)
    assert chunks and all(c.end - c.start <= MAX_CHARS for c in chunks)
    covered = "".join(text[c.start:c.end] for c in chunks)
    assert covered.replace("\n", "").replace(" ", "") == text.replace("\n", "").replace(" ", "")
    assert all(chunks[i].end <= chunks[i + 1].start for i in range(len(chunks) - 1))
    assert embedding_text(unit, chunks[0]).startswith("X-Gesetz – § 1 X\n")


def test_classification():
    assert tier_for("BPGG", "BG")[0] == "core"
    assert tier_for("AbkSozSi_Tuerkei", "SVAbk")[0] == "specialist"
    assert tier_for("KrankenO_GKK_Burgenland_2005", "KrankenO") == ("specialist", "superseded or historical version")
    assert tier_for("DO.A_2005", "DO")[0] == "specialist"
    assert tier_for("EG-KoordV_883_2004", "V Eur")[0] == "context"
    assert tier_for("Rehabilitationsplan_(Stammfassung)", "sonstiges")[0] == "context"
    assert insurers_for("GSVG") == ["svs"] and insurers_for("B-KUVG") == ["bvaeb"]
    assert insurers_for("Satzung_OEGK_2025") == ["oegk"] and insurers_for("ASVG") == []
    assert region_for("GO-LSA_OEGK_W") == "wien" and region_for("KrankenO_GKK_Burgenland_2005") == "burgenland"
    assert region_for("BPGG") == "at"


def _med_line(pharma, group, name, box, codes, pack, kvp, divis="", max_packs=""):
    """Fixed-width line with fields at the positions measured on the real export."""
    chars = [" "] * 196

    def put(start, text):
        chars[start:start + len(text)] = text

    put(0, pharma); put(9, group); put(18, name); put(118, box); put(121, codes)
    put(131 - len(pack), pack); put(140 - len(str(kvp)), str(kvp)); put(158, divis); put(164, max_packs)
    return "".join(chars)


def test_eko_parsing(tmp_path: Path):
    lines = [
        _med_line("0119273", "124345", "Mutaflor Kaps.", "Y", "RE1", "20St", 1740),
        _med_line("0001318", "008853", "Akineton 2 mg Tabl.", "G", "KNP", "50St", 605, "T2", "2"),
    ]
    (tmp_path / "medikament.txt").write_text("\r\n".join(lines) + "\r\n", encoding="latin-1")
    (tmp_path / "regeltext_v2.txt").write_text("|0119273|;|Kosten&uuml;bernahme m&ouml;glich.<br />Zweiter Satz.|\r\n", encoding="latin-1")
    meds = {m.pharma_nr: m for m in eko.parse_medications(tmp_path)}
    m = meds["0119273"]
    assert (m.box, m.codes, m.pack_size, m.kvp_cents) == ("yellow", ["RE1"], "20 St", 1740)
    assert m.rule_text == "Kostenübernahme möglich.\nZweiter Satz."
    a = meds["0001318"]
    assert (a.box, a.codes, a.divisibility, a.max_packs) == ("green", ["K", "N", "P"], "T2", 2)
    units = list(eko.iter_eko_units(list(meds.values()), "2026-09-23"))
    assert len(units) == 1 and units[0].unit_key == "eko:0119273" and "Gelber Bereich (RE1)" in units[0].text


def test_eko_codes_and_atc():
    assert eko.normalize_codes(["ADL", "DSX", "IND", "L3"]) == ["A", "D", "L", "DSX", "IND", "L3"]
    assert eko.code_text("L3") == "Langzeitbewilligung für 3 Monate möglich."
    assert eko.split_atc_line("A02BCProtonenpumpenhemmer   ") == ("A02BC", "Protonenpumpenhemmer")
    assert eko.split_atc_line("A02BC02Pantoprazol") == ("A02BC02", "Pantoprazol")
    assert eko.split_atc_line("AAlimentäres System") == ("A", "Alimentäres System")


def test_pdf_text_cleaning_and_order():
    assert pdfs.clean_block("Rehabilita-\ntionseinrichtungen ist") == "Rehabilitationseinrichtungen ist"
    assert pdfs.clean_block("Kranken-\nund Unfallversicherung") == "Kranken- und Unfallversicherung"
    assert pdfs.clean_block("Da­\nrüber") == "Darüber"
    assert pdfs.merge_continuations(["• Gewährung von ortho-", "pädischen Behelfen", "Neuer Absatz"]) == [
        "• Gewährung von orthopädischen Behelfen", "Neuer Absatz"]
    blocks = [  # spread: left half two columns, right half one column
        (450, 60, 600, 80, "rechts oben"), (38, 300, 200, 320, "links unten"),
        (221, 60, 390, 80, "mitte oben"), (38, 60, 200, 80, "links oben"),
    ]
    assert pdfs.order_column_blocks(blocks, 839) == ["links oben", "links unten", "mitte oben", "rechts oben"]
