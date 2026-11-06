import pymupdf
import pytest

from sv_knowledge.documents import extract, rules, verify
from test_tools import err, ok

S = "doc-test-session-00000001"

PAGES = [
    """Krankenhaus-Entlassungsbefund
Abteilung für Innere Medizin – Entlassungsmanagement
1. Patientinnendaten
Name
Erna Muster
Geburtsdatum
02.05.1940
Wohnadresse
Teststraße 5, 1100 Wien
Familienstand
Verwitwet
2. Aufnahmediagnosen
Hauptdiagnose: Fortgeschrittenes Bronchialkarzinom. Eine Rehabilitation ist derzeit nicht möglich.
4. Befund bei Entlassung
Pflegebedarf: Unterstützung beim Duschen und bei der Haushaltsführung.""",
    """7. Empfehlung zur medizinischen Rehabilitation
Empfehlung: Prüfung einer stationären onkologischen Rehabilitation nach Abschluss der geplanten Chemotherapie.
8. Sozialversicherungsrechtliche und soziale Hinweise
•
Aufgrund des längerfristigen Unterstützungsbedarfs soll geprüft werden, ob die Voraussetzungen für Pflegegeld erfüllt sind.
9. Offene Aufgaben nach der Entlassung
Aufgabe
Zuständigkeit / nächste Schritte
Termin zur hausärztlichen Kontrolle vereinbaren
Patientin bzw. Vertrauensperson
Aktuellen Medikationsplan abstimmen
Hausärztin
Rezeptgebührenbefreiung prüfen
Patientin""",
]


def letter_pdf() -> bytes:
    doc = pymupdf.open()
    for text in PAGES:
        page = doc.new_page()
        y = 50
        for line in text.split("\n"):
            page.insert_text((40, y), line, fontsize=9)
            y += 13
    return doc.tobytes()


# ------------------------------------------------------------------ rules + verification


def test_rules_extract_only_explicit_administrative_facts():
    r = rules.extract("d", PAGES)
    assert r["document_type"] == "entlassungsbrief"
    by = {(f["type"], f.get("key") or f.get("category") or f.get("area")): f for f in r["facts"]}
    assert by[("identity", "person.family_name")]["value"] == "Muster"
    assert by[("identity", "address.postal_code")]["value"] == "1100"
    reha = by[("recommendation", "rehabilitation")]
    assert (reha["page"], reha["setting"], reha["rehab_field"], reha["status"]) == (2, "stationaer", "onkologie", "zu_pruefen")
    assert ("recommendation", "pflegegeld") in by
    assert {k[1] for k in by if k[0] == "open_task"} == {"hausarzt_kontrolle", "rezeptgebuehrenbefreiung"}  # medication task skipped
    assert {k[1] for k in by if k[0] == "support_need"} == {"koerperpflege", "haushalt"}
    # nothing from the diagnosis section, not even its mention of rehabilitation
    assert all("Bronchialkarzinom" not in f["quote"] and "derzeit nicht" not in f["quote"] for f in r["facts"])


def test_finalize_verifies_quotes_categories_and_rewrites_summaries():
    med = verify.MedicalFilter({"Pantoprazol"})
    candidates = [
        {"type": "recommendation", "category": "rehabilitation", "page": 2, "quote": "Prüfung einer stationären onkologischen Rehabilitation",
         "summary": "Wegen Bronchialkarzinom Reha nötig", "timing_text": "nach Abschluss der geplanten Chemotherapie"},
        {"type": "recommendation", "category": "pflegegeld", "page": 2, "quote": "Pflegegeld wird dringend benötigt"},  # not on page
        {"type": "recommendation", "category": "kur", "page": 2, "quote": "Prüfung einer stationären onkologischen Rehabilitation"},  # wrong category
        {"type": "identity", "key": "person.family_name", "value": "Huber", "page": 1, "quote": "Name Erna Muster"},  # value not in quote
        {"type": "support_need", "area": "einkauf", "page": 1, "quote": "Unterstützung beim Duschen"},  # area not in quote
        {"type": "diagnosis", "page": 1, "quote": "Hauptdiagnose: Fortgeschrittenes Bronchialkarzinom."},  # type not allowed
        {"type": "open_task", "category": "rezeptgebuehrenbefreiung", "page": 2, "quote": "Rezeptgebührenbefreiung prüfen",
         "responsible_text": "Pantoprazol-Ambulanz"},
    ]
    facts = extract.finalize("d", PAGES, candidates, med)
    assert [(f["type"], f.get("category")) for f in facts] == [("recommendation", "rehabilitation"), ("open_task", "rezeptgebuehrenbefreiung")]
    reha, task = facts
    assert reha["summary"] == "Stationäre Rehabilitation soll geprüft werden." and reha["sensitivity"] == "health"
    assert reha["timing_text"] == "nach Abschluss der laufenden Behandlung"
    assert "responsible_text" not in task and task["sensitivity"] == "administrative"  # substance name filtered
    assert all(med.clean(f["summary"]) for f in facts)


LETTER_UNNUMBERED = """Entlassungsbrief
Landesklinikum Beispielort, Abteilung für Orthopädie
Diagnosen:
M16.1 Koxarthrose rechts, Hüft-TEP rechts. Eine Rehabilitation ist derzeit nicht möglich.
Laborwerte: CRP 80 mg/l, Hb 10,1 g/dl.
Medikation:
Ramipril 5 mg, Enoxaparin 40 mg. Kontrolle beim Hausarzt in 3 Tagen wegen Ramipril.
{heading}
Empfohlen: Anschlussheilverfahren orthopädisch.
Mobile Hauskrankenpflege wird empfohlen.
Kontrolle in der orthopädischen Ambulanz in 6 Wochen.
Eine Ernährungsberatung ist derzeit nicht erforderlich."""


@pytest.mark.parametrize("heading", ["Empfehlungen:", "Empfehlung", "EMPFEHLUNGEN:", "**Empfehlungen:**", "Weiteres Procedere:",
                                     "Procedere", "Therapieempfehlung(en):", "THERAPIEEMPFEHLUNGEN", "4. Empfehlungen"])
def test_unnumbered_recommendation_heading_is_a_section(heading):
    page = LETTER_UNNUMBERED.format(heading=heading)
    facts = extract.finalize("d", [page], rules.extract("d", [page])["facts"], verify.MedicalFilter({"Ramipril", "Enoxaparin"}))
    recs = {f["category"]: f for f in facts if f["type"] == "recommendation"}
    assert set(recs) == {"rehabilitation", "mobile_pflege", "facharzt_kontrolle"}  # no "nicht erforderlich", nothing from Medikation
    assert recs["rehabilitation"]["rehab_field"] == "bewegungs_stuetzapparat"
    assert recs["rehabilitation"]["summary"] == "Rehabilitation (Anschlussheilverfahren) wird empfohlen."
    assert recs["mobile_pflege"]["evidence"]["quote"] == "Mobile Hauskrankenpflege wird empfohlen."
    # the letter's own time span, no invented frequency ("regelmäßig")
    assert recs["facharzt_kontrolle"]["summary"] == "Kontrolltermin in der Fachambulanz wahrnehmen (in 6 Wochen)."
    text = " ".join(f["summary"] + f["evidence"]["quote"] for f in facts)
    assert not any(w in text for w in ("CRP", "Ramipril", "Enoxaparin", "M16", "Koxarthrose", "regelmäßig"))


@pytest.mark.parametrize("sentence,category", [
    ("Anschlussheilverfahren (AHV) in einer Rehabilitationseinrichtung beantragen.", "rehabilitation"),
    ("Ein AHV wird empfohlen.", "rehabilitation"),
])
def test_anschlussheilverfahren_is_rehabilitation(sentence, category):
    assert verify.category_of(sentence) == category


@pytest.mark.parametrize("sentence", [
    "Eine Ernährungsberatung ist derzeit nicht erforderlich.",
    "Keine Reha notwendig.",
    "Eine Rehabilitation wird nicht empfohlen.",
    "Mobile Pflege entfällt.",
    "Kein Bedarf an mobiler Pflege.",
])
def test_negated_recommendations_are_not_taken_over(sentence):
    page = f"Entlassungsbrief\nKlinik Test\nEmpfehlungen:\n{sentence}"
    assert [f for f in rules.extract("d", [page])["facts"] if f["type"] == "recommendation"] == []
    candidate = {"type": "recommendation", "category": verify.category_of(sentence), "page": 1, "quote": sentence}
    assert extract.finalize("d", [page], [candidate], verify.MedicalFilter()) == []  # LLM path as well


def test_negation_in_one_clause_keeps_the_other_recommendation():
    stmt = "Mobile Hauskrankenpflege wird empfohlen, eine Ernährungsberatung ist nicht erforderlich."
    assert not verify.negated(stmt, "mobile_pflege") and verify.negated(stmt, "ernaehrungsberatung")


def test_control_summary_copies_written_interval_only():
    fact = {"type": "recommendation", "category": "hausarzt_kontrolle", "status": "empfohlen"}
    assert verify.summary_for(fact, "Kontrolle beim Hausarzt in 1 Woche.") == "Termin zur hausärztlichen Kontrolle vereinbaren (in 1 Woche)."
    fact["category"] = "facharzt_kontrolle"
    assert verify.summary_for(fact, "Vorstellung in der Ambulanz bei Bedarf.") == "Kontrolltermin in der Fachambulanz wahrnehmen."


def test_medical_filter():
    med = verify.MedicalFilter({"Amlodipin"})
    assert not med.clean("Kontrolle der Nierenfunktion") and not med.clean("C20 Rektum") and not med.clean("Amlodipin 5 mg")
    assert med.clean("Termine koordinieren") and med.clean("Patientin bzw. Vertrauensperson")


# ------------------------------------------------------------------ tools


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def extract(self, pages):
        self.calls += 1
        return [
            {"type": "recommendation", "category": "fahrtkosten", "page": 2,  # hallucinated: not in the text
             "quote": "Fahrtkosten zur Chemotherapie werden übernommen", "source": "llm"},
            {"type": "recommendation", "category": "sozialberatung", "page": 2,  # category keyword not in quote
             "quote": "Rezeptgebührenbefreiung prüfen", "source": "llm"},
        ]

    def transcribe(self, data, mime):
        return PAGES[0]


@pytest.fixture()
def svc(service_factory):
    s = service_factory()
    yield s
    s.private.delete_session(S)


def test_upload_extract_and_isolation(svc):
    svc.llm = FakeLLM()
    up = svc.upload_document(S, "brief.pdf", "application/pdf", letter_pdf())
    assert up["extraction_status"] == "ready" and up["document_type"] == "entlassungsbrief" and svc.llm.calls == 1
    r = ok_session(svc, "extract_document_facts", {"document_id": up["document_id"]})
    categories = {f.get("category") for f in r["facts"]}
    assert "fahrtkosten" not in categories and "sozialberatung" not in categories  # LLM hallucinations dropped
    assert r["medical_content_excluded"] is True and {"rehabilitation", "pflegegeld"} <= categories
    only = ok_session(svc, "extract_document_facts", {"document_id": up["document_id"], "fact_types": ["identity"]})
    assert {f["type"] for f in only["facts"]} == {"identity"}
    docs = ok_session(svc, "list_documents", {})["documents"]
    assert [d["document_id"] for d in docs] == [up["document_id"]]
    assert svc.call("extract_document_facts", {"document_id": up["document_id"]}, session="someone-else-000000")["error"]["code"] == "not_found"
    assert err(svc, "list_documents", {})["code"] == "invalid_arguments"  # no session


def test_unsupported_documents(svc):
    assert svc.upload_document(S, "x.docx", "application/msword", b"x")["error"]["code"] == "unsupported_document"
    img = svc.upload_document(S, "foto.jpg", "image/jpeg", b"\xff\xd8\xff")  # no LLM configured → cannot read photos
    assert img["extraction_status"] == "unsupported"
    assert svc.call("extract_document_facts", {"document_id": img["document_id"]}, session=S)["error"]["code"] == "unsupported_document"


def ok_session(svc, tool, args):
    result = svc.call(tool, args, session=S)
    assert "error" not in result, result
    assert svc.contract.response_errors(tool, result) == []
    return result


def test_profile_with_document_evidence_and_prefill(svc):
    up = svc.upload_document(S, "brief.pdf", "application/pdf", letter_pdf())
    facts = ok_session(svc, "extract_document_facts", {"document_id": up["document_id"], "fact_types": ["identity"]})["facts"]
    values = [{"key": f["key"], "value": f["value"], "origin": "document", "evidence": f["evidence"]} for f in facts]
    values.append({"key": "person.given_name", "value": "Berta", "origin": "document",
                   "evidence": {"document_id": up["document_id"], "page": 1, "quote": "Name Berta Muster"}})
    u = ok_session(svc, "update_profile", {"create_person": {"relationship": "mother"}, "values": values})
    assert u["rejected"] == [{"key": "person.given_name", "code": "evidence_not_found",
                              "message": "The quote does not occur on that page of one of your documents."}]
    mother = u["person_id"]
    profile = ok_session(svc, "get_profile", {"person_id": mother})["persons"][0]
    assert profile["relationship"] == "mother" and {v["origin"] for v in profile["values"]} == {"document"}
    assert err(svc, "get_profile", {"person_id": "p_unknown0"})["code"] in ("invalid_arguments", "not_found")

    r = ok_session(svc, "prefill_form", {"form_id": "pva_pflegegeld", "applicant_person_id": mother,
                                         "document_ids": [up["document_id"]]})
    assert [(f["field_id"], f["value"], f["origin"]) for f in r["filled"]] == [("Fam.Name", "Muster", "profile")]
    # a user correction in the profile that disagrees with the document becomes a conflict, not a guess
    ok_session(svc, "update_profile", {"person_id": mother, "values": [
        {"key": "person.family_name", "value": "Mustermann", "origin": "user_stated"}]})
    r2 = ok_session(svc, "prefill_form", {"form_id": "pva_pflegegeld", "draft_id": r["draft_id"]})
    assert r2["conflicts"][0]["field_id"] == "Fam.Name" and r2["status"] == "incomplete"
    assert {c["origin"] for c in r2["conflicts"][0]["candidates"]} == {"profile", "document"}
    # the user's statement in the conversation resolves it
    r3 = ok_session(svc, "prefill_form", {"form_id": "pva_pflegegeld", "draft_id": r["draft_id"], "values": [
        {"key": "person.family_name", "value": "Muster", "origin": "user_stated"}]})
    assert r3["conflicts"] == [] and r3["filled"][0]["origin"] == "user_stated"
    # health field from a document is refused
    r4 = ok_session(svc, "prefill_form", {"form_id": "pva_pflegegeld", "draft_id": r["draft_id"], "values": [
        {"field_id": "Leiden", "value": "Bronchialkarzinom", "origin": "document",
         "evidence": {"document_id": up["document_id"], "page": 1, "quote": "Fortgeschrittenes Bronchialkarzinom"}}]})
    assert any(x.get("field_id") == "Leiden" and x["code"] == "not_applicable" for x in r4["rejected"])
    assert svc.private.delete_session(S) > 0


# ------------------------------------------------------------------ exact value checks (regression)

from sv_knowledge.documents.extract import value_in_quote  # noqa: E402


def make_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((40, 50 + 13 * i), line, fontsize=9)
    return doc.tobytes()


ELGA = ["Befund Bildgebende Diagnostik", "vom 2. März 2026 um 10:00 Uhr | Version: 1", "Patient:",
        "Eva Beispiel (W) geb. 01.01.1990 SVNR: 1234010190", "Besuch:", "Testklinikum"]


@pytest.mark.parametrize("value,expected", [("1990-01-01", True), ("1990-12-31", False), ("1990-01-10", False),
                                            ("1991-01-01", False)])
def test_birth_date_must_match_exactly(value, expected):
    assert value_in_quote("person.birth_date", value, "Geburtsdatum 01.01.1990") is expected
    assert value_in_quote("person.birth_date", value, "geb. 1. Jänner 1990") is expected


@pytest.mark.parametrize("quote,male,female", [("Geschlecht weiblich", False, True), ("Eva Beispiel (W)", False, True),
                                               ("Geschlecht männlich", True, False), ("Max Beispiel (M)", True, False)])
def test_sex_must_match_its_own_marker(quote, male, female):
    assert value_in_quote("person.sex", "male", quote) is male
    assert value_in_quote("person.sex", "female", quote) is female
    assert value_in_quote("person.sex", "diverse", quote) is False


def test_other_values_must_match_whole_words():
    assert not value_in_quote("address.city", "Wien", "1030 Wiener Neustadt")
    assert not value_in_quote("address.postal_code", "1030", "PLZ 10301")
    assert not value_in_quote("person.given_name", "Anna", "Name Annabell Berger")
    assert value_in_quote("person.given_name", "Anna", "Name Anna Berger")


def test_finalize_drops_identity_facts_that_the_quote_does_not_state():
    pages = ["\n".join(ELGA)]
    quote = "Eva Beispiel (W) geb. 01.01.1990"
    facts = extract.finalize("d", pages, [
        {"type": "identity", "key": "person.birth_date", "value": "1990-12-31", "page": 1, "quote": quote},
        {"type": "identity", "key": "person.sex", "value": "male", "page": 1, "quote": quote},
        {"type": "identity", "key": "person.birth_date", "value": "1990-01-01", "page": 1, "quote": quote},
        {"type": "identity", "key": "person.sex", "value": "female", "page": 1, "quote": quote},
    ], verify.MedicalFilter())
    assert [(f["key"], f["value"]) for f in facts] == [("person.birth_date", "1990-01-01"), ("person.sex", "female")]


def test_update_profile_and_prefill_reject_imprecise_document_evidence(svc):
    up = svc.upload_document(S, "befund.pdf", "application/pdf", make_pdf(ELGA))
    assert up["extraction_status"] == "ready"
    extracted = {(f["key"], f["value"]) for f in ok_session(svc, "extract_document_facts",
                                                              {"document_id": up["document_id"], "fact_types": ["identity"]})["facts"]}
    assert ("person.birth_date", "1990-01-01") in extracted and ("person.sex", "female") in extracted
    ev = {"document_id": up["document_id"], "page": 1, "quote": "Eva Beispiel (W) geb. 01.01.1990"}
    u = ok_session(svc, "update_profile", {"person_id": "self", "values": [
        {"key": "person.birth_date", "value": "1990-12-31", "origin": "document", "evidence": ev},  # same year only
        {"key": "person.sex", "value": "male", "origin": "document", "evidence": ev},             # other sex
        {"key": "person.family_name", "value": "Beispielmann", "origin": "document", "evidence": ev},  # not a whole word
    ]})
    assert u["updated"] == [] and {(r["key"], r["code"]) for r in u["rejected"]} == {
        ("person.birth_date", "evidence_not_found"), ("person.sex", "evidence_not_found"),
        ("person.family_name", "evidence_not_found")}
    u = ok_session(svc, "update_profile", {"person_id": "self", "values": [
        {"key": "person.birth_date", "value": "01.01.1990", "origin": "document", "evidence": ev},  # German format, exact
        {"key": "person.sex", "value": "female", "origin": "document", "evidence": ev}]})
    assert u["updated"] == ["person.birth_date", "person.sex"] and u["rejected"] == []
    profile = {v["key"]: v["value"] for v in ok_session(svc, "get_profile", {"person_id": "self"})["persons"][0]["values"]}
    assert profile == {"person.birth_date": "1990-01-01", "person.sex": "female"}
    # the same imprecise evidence is refused when handed directly to prefill_form
    r = ok_session(svc, "prefill_form", {"form_id": "pva_pflegegeld", "use_profile": False, "values": [
        {"key": "person.birth_date", "value": "1990-12-31", "origin": "document", "evidence": ev},
        {"key": "person.sex", "value": "male", "origin": "document", "evidence": ev}]})
    assert {(x.get("key"), x["code"]) for x in r["rejected"]} >= {("person.birth_date", "evidence_not_found"),
                                                                 ("person.sex", "evidence_not_found")}


def test_birth_date_validation():
    import datetime as dt

    from sv_knowledge.forms.values import InvalidValue, normalize

    assert normalize("person.birth_date", "14.3.1948") == "1948-03-14"
    for bad in [(dt.date.today() + dt.timedelta(days=1)).isoformat(), "1948-02-30", "19480314", "1948-W11-1", "14.03.48"]:
        with pytest.raises(InvalidValue):
            normalize("person.birth_date", bad)
