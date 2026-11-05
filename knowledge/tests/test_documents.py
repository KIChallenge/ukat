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
