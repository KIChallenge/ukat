from pathlib import Path

import pytest

from sv_knowledge.catalog import CatalogError
from sv_knowledge.config import load_settings
from sv_knowledge.forms import pdf, prefill
from sv_knowledge.forms.registry import load_form
from sv_knowledge.forms.values import InvalidValue, iban_valid, normalize, svnr_valid
from test_tools import err, ok

SESSION = "test-session-0000000001"


def valid_svnr(birth="140348"):
    return next(f"{n:03d}{c}{birth}" for n in range(100, 999) for c in range(10) if svnr_valid(f"{n:03d}{c}{birth}"))


# ------------------------------------------------------------------ values


def test_value_validation():
    svnr = valid_svnr()
    assert normalize("person.svnr", svnr[:4] + " " + svnr[4:]) == svnr
    with pytest.raises(InvalidValue):
        normalize("person.svnr", "1234567890" if not svnr_valid("1234567890") else "1234567891")
    assert iban_valid("AT611904300234573201") and not iban_valid("AT611904300234573202")
    assert normalize("bank.iban", "at61 1904 3002 3457 3201") == "AT611904300234573201"
    assert normalize("person.birth_date", "1948-03-14") == "1948-03-14"
    for key, bad in [("person.birth_date", "14.03.48"), ("address.postal_code", "10300"[:3]), ("person.sex", "w"),
                     ("care.pflegegeld_level", 9), ("person.email", "nope")]:
        with pytest.raises(InvalidValue):
            normalize(key, bad)


def test_compose_optional_segments():
    t = "{address.house_number}[/{address.stair}][/{address.door}]"
    assert prefill.compose(t, {"address.house_number": "12"}) == "12"
    assert prefill.compose(t, {"address.house_number": "12", "address.door": "5"}) == "12/5"
    assert prefill.compose(t, {}) is None
    assert prefill.compose("{person.given_name} {person.family_name}", {"person.given_name": "Anna"}) is None


# ------------------------------------------------------------------ prefill logic on a synthetic registry

FORM = {"fields": [
    {"field_id": "Name", "label": "Name", "type": "text", "options": [], "required": True, "key": "person.family_name",
     "compose": None, "policy": "auto", "health_related": False, "subject": "applicant", "max_length": 30},
    {"field_id": "Stabü", "label": "Staatsbürgerschaft", "type": "choice", "required": False, "key": "person.citizenship",
     "options": [{"value": "AT", "label": "Österreich", "state": "01"},
                 {"value": "andere", "label": "andere", "state": "02", "wildcard": True}],
     "compose": None, "policy": "auto", "health_related": False, "subject": "applicant"},
    {"field_id": "RepName", "label": "Name ausfüllende Person", "type": "text", "options": [], "required": True,
     "key": "person.family_name", "compose": None, "policy": "auto", "health_related": False, "subject": "representative"},
    {"field_id": "Leiden", "label": "Leiden", "type": "text", "options": [], "required": True, "key": None, "compose": None,
     "policy": "confirm", "health_related": True, "subject": "applicant", "max_length": 20, "continues_in": "Leiden2"},
    {"field_id": "Leiden2", "label": "Leiden (Fortsetzung)", "type": "text", "options": [], "required": False, "key": None,
     "compose": None, "policy": "confirm", "health_related": True, "subject": "applicant", "max_length": 20},
    {"field_id": "Diagnose", "label": "Diagnose", "type": "text", "options": [], "required": False, "key": None,
     "compose": None, "policy": "institution_only", "health_related": False, "subject": "applicant"},
    {"field_id": "Datum", "label": "Datum", "type": "date", "options": [], "required": False, "key": None,
     "compose": "{today}", "policy": "confirm", "health_related": False, "subject": "applicant"},
]}


def kv(key, value, subject="applicant", origin="user_stated"):
    return {"key": key, "value": value, "subject": subject, "origin": origin}


def test_prefill_rules():
    r = prefill.run(FORM, [kv("person.family_name", "Berger"), kv("person.citizenship", "DE")],
                    [{"field_id": "Diagnose", "value": "x", "origin": "user_stated"},
                     {"field_id": "Leiden", "value": "aus dem Befund", "origin": "document"}], has_representative=False)
    assert r.pdf_values["Name"] == "Berger" and r.pdf_values["Stabü"] == "02"  # wildcard option for non-AT
    assert {x["code"] for x in r.rejected} == {"institution_only", "not_applicable"}
    assert [m["field_id"] for m in r.missing] == ["Leiden"]  # representative not required without representative
    assert [c["field_id"] for c in r.needs_confirmation] == ["Datum"]  # derived value in a confirm field
    assert "Diagnose" not in r.pdf_values


def test_composition_keeps_document_provenance():
    form = {"fields": [{"field_id": "Voll", "label": "Name", "type": "text", "options": [], "required": False, "key": None,
                        "compose": "{person.family_name} {person.given_name}", "policy": "auto", "health_related": False,
                        "subject": "applicant"}]}
    from_doc = prefill.run(form, [kv("person.family_name", "Muster", origin="document"), kv("person.given_name", "Maria")], [], False)
    assert from_doc.filled == [{"field_id": "Voll", "label": "Name", "value": "Muster Maria", "origin": "document"}]
    stated = prefill.run(form, [kv("person.family_name", "Muster"), kv("person.given_name", "Maria")], [], False)
    assert stated.filled[0]["origin"] == "derived"


def test_prefill_continuation_and_representative():
    text = "braucht Hilfe beim Duschen und Kochen"  # 37 chars: fits Leiden (20) + Leiden2 (20)
    r = prefill.run(FORM, [kv("person.family_name", "Berger")],
                    [{"field_id": "Leiden", "value": text, "origin": "user_stated"}], has_representative=True)
    assert (r.pdf_values["Leiden"] + " " + r.pdf_values["Leiden2"]) == text
    assert len(r.pdf_values["Leiden"]) <= 20
    assert [m["field_id"] for m in r.missing] == ["RepName"]
    too_long = prefill.run(FORM, [], [{"field_id": "Leiden", "value": "x" * 60, "origin": "user_stated"}], False)
    assert any(x["code"] == "invalid_value" for x in too_long.rejected)


# ------------------------------------------------------------------ PDF layer and registry validation


def test_pdf_fill_roundtrip(tmp_path):
    from conftest import make_form_pdf

    path = make_form_pdf(tmp_path / "f.pdf")
    inv = {f.name: f for f in pdf.inventory(path)}
    assert inv["Leiden"].max_length == 20 and inv["Pflegeberatung"].kind == "checkbox"
    values = pdf.read_values(pdf.fill(path, {"Fam.Name": "Berger", "Pflegeberatung": True}))
    assert values == {"Fam.Name": "Berger", "Pflegeberatung": "Yes"}


def test_registry_rejects_incomplete_or_wrong_mappings(tmp_path):
    from conftest import FORM_DETAIL, make_form_pdf

    path = make_form_pdf(tmp_path / "f.pdf")
    spec = {"form_id": "t", "title": "T", "file": "f.pdf", "authority": "pva"}
    form = load_form(spec, FORM_DETAIL, path)
    arzt = next(f for f in form["fields"] if f["field_id"] == "Arzt")
    assert arzt["policy"] == "institution_only" and not arzt["required"]
    missing_section = {**FORM_DETAIL, "sections": FORM_DETAIL["sections"][:2]}
    with pytest.raises(CatalogError, match="not assigned"):
        load_form(spec, missing_section, path)
    with pytest.raises(CatalogError, match="unknown canonical key"):
        load_form(spec, {**FORM_DETAIL, "fields": {"Fam.Name": {"key": "person.nickname"}}}, path)
    with pytest.raises(CatalogError, match="unknown PDF field"):
        load_form(spec, {**FORM_DETAIL, "fields": {"Nope": {"key": "person.family_name"}}}, path)


# ------------------------------------------------------------------ tools


def test_form_tools(service_factory):
    svc = service_factory()
    cards = ok(svc, "list_forms", {"benefit_id": "pflegegeld"})["forms"]
    assert cards[0]["form_id"] == "pva_pflegegeld" and set(cards[0]["filled_by"]) == {"applicant", "physician"}
    summary = ok(svc, "get_form", {"form_id": "pva_pflegegeld"})
    assert [s["section_id"] for s in summary["sections"]] == ["person", "bedarf", "arzt"]
    fields = ok(svc, "get_form", {"form_id": "pva_pflegegeld", "view": "fields", "section_id": "bedarf"})["fields"]
    assert fields[0]["health_related"] and fields[0]["fill_policy"] == "confirm"
    assert err(svc, "get_form", {"form_id": "pva_pflegegeld", "view": "fields", "section_id": "x"})["code"] == "not_found"


def test_prefill_form_tool_drafts_are_session_scoped(service_factory):
    svc = service_factory()
    assert err(svc, "prefill_form", {"form_id": "pva_pflegegeld"})["code"] == "invalid_arguments"  # no session
    r = svc.call("prefill_form", {"form_id": "pva_pflegegeld", "values": [
        {"key": "person.family_name", "value": "Berger", "origin": "user_stated"},
        {"field_id": "Arzt", "value": "Dr. X", "origin": "user_stated"}]}, session=SESSION)
    assert svc.contract.response_errors("prefill_form", r) == []
    assert r["status"] == "incomplete" and [m["field_id"] for m in r["missing_required"]] == ["Leiden"]
    assert r["rejected"][0]["code"] == "institution_only" and r["left_for_others"][0]["filled_by"] == "physician"
    r2 = svc.call("prefill_form", {"form_id": "pva_pflegegeld", "draft_id": r["draft_id"], "values": [
        {"field_id": "Leiden", "value": "Hilfe beim Duschen", "origin": "user_stated"}]}, session=SESSION)
    assert (r2["revision"], r2["status"]) == (2, "ready_for_review")
    _, data = svc.private.get_pdf(SESSION, r2["file"]["file_ref"])
    assert pdf.read_values(data) == {"Fam.Name": "Berger", "Leiden": "Hilfe beim Duschen"}
    assert svc.private.get_pdf("other-session-00000000", r2["draft_id"]) is None
    other = svc.call("prefill_form", {"form_id": "pva_pflegegeld", "draft_id": r["draft_id"]}, session="other-session-00000000")
    assert other["error"]["code"] == "not_found"


DATA = load_settings().data_dir


@pytest.mark.skipif(not (DATA / "Anträge und Formulare").is_dir(), reason="challenge data not available")
def test_real_form_registry_loads_and_prefills():
    from sv_knowledge.forms.registry import load_registry

    settings = load_settings()
    reg = load_registry(settings.catalog_dir, settings.data_dir)
    assert len(reg) == 7 and sum(len(f["fields"]) for f in reg.values()) == 416
    assert all(f["policy"] == "institution_only" for f in reg["reha_nach_unfall"]["fields"])
    form = reg["pva_pflegegeld"]
    r = prefill.run(form, [kv("person.family_name", "Berger"), kv("person.marital_status", "verwitwet"),
                           kv("address.house_number", "12"), kv("address.door", "5")], [], has_representative=False)
    assert r.pdf_values["Personenstand"] == "03" and r.pdf_values["Hausnummer, Stiege, Tür"] == "12/5"
    template = settings.data_dir / form["file"]
    if template.exists():
        assert pdf.read_values(pdf.fill(template, r.pdf_values))["Personenstand"] == "03"


def test_eltern_kind_pass_is_found_under_its_old_name():
    """„Mutter-Kind-Pass“ is what many people still call it; the entry must be found under that name."""
    from pathlib import Path
    from sv_knowledge.catalog import load_yaml
    raw = next(b for b in load_yaml(Path(__file__).resolve().parents[1] / "catalog" / "benefits.yaml")
               if b["benefit_id"] == "eltern_kind_pass")
    assert any("Mutter-Kind-Pass" in s for s in raw["search_phrases"])
