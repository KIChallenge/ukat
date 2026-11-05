"""Form registry: curated YAML (catalog/forms/<form_id>.yaml) merged with the
PDF field inventory. Loading fails unless every PDF field is assigned to a
section and every override names an existing field, key and option state.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from ..catalog import AUTHORITIES, CatalogError, load_yaml
from .pdf import PdfField, inventory

CANONICAL_KEYS = {
    "person.family_name", "person.given_name", "person.title", "person.former_names", "person.birth_date",
    "person.sex", "person.svnr", "person.citizenship", "person.birth_country", "person.marital_status",
    "person.marital_status_since", "person.phone", "person.email", "address.street", "address.house_number",
    "address.stair", "address.door", "address.postal_code", "address.city", "address.country",
    "insurance.health_insurer", "insurance.pension_insurer", "insurance.employer", "care.pflegegeld_level",
    "care.pflegegeld_authority", "care.uses_wheelchair", "bank.account_holder", "bank.iban", "fsw.customer_number",
}
FILLED_BY = {"applicant", "physician", "institution"}
SUBJECTS = {"applicant", "representative", "insured", "contact", "other"}
POLICIES = {"auto", "confirm", "institution_only", "signature_only"}
CHANNELS = {"post", "email", "fax", "online", "in_person", "via_physician", "via_hospital"}
FIELD_KEYS = {"key", "compose", "map", "yesno", "labels", "required", "health", "ask", "policy", "format",
              "skip_values", "label", "continues_in"}
_PLACEHOLDER = re.compile(r"\{([a-z_.]+)\}")


def _decode_state(state: str) -> str:
    return state.replace("#20", " ").replace("#2F", "/").replace("#2C", ",").strip()


def _option_label(pdf_field: PdfField, state: str, printed: str) -> str:
    decoded = _decode_state(state)
    if re.fullmatch(r"[A-Za-zÄÖÜäöüß ,./()-]{3,}", decoded):  # descriptive state name beats run-together print
        return decoded.replace("ae", "ä") if decoded.endswith("aennlich") else decoded
    return printed or decoded


def load_form(spec: dict, detail: dict, pdf_path: Path) -> dict:
    form_id = spec["form_id"]
    where = f"form {form_id}"
    import pymupdf

    pdf_fields = {f.name: f for f in inventory(pdf_path)}
    page_count = pymupdf.open(pdf_path).page_count
    overrides: dict = detail.get("fields") or {}
    for name, ov in overrides.items():
        if name not in pdf_fields:
            raise CatalogError(f"{where}: field override for unknown PDF field {name!r}")
        if set(ov) - FIELD_KEYS:
            raise CatalogError(f"{where}.{name}: unknown override keys {set(ov) - FIELD_KEYS}")
        if ov.get("key") and ov["key"] not in CANONICAL_KEYS:
            raise CatalogError(f"{where}.{name}: unknown canonical key {ov['key']}")
        for k in _PLACEHOLDER.findall(ov.get("compose", "")):
            if k not in CANONICAL_KEYS and k != "today":
                raise CatalogError(f"{where}.{name}: unknown key {k} in compose")
        states = {o.state for o in pdf_fields[name].options}
        if states:  # choice field: every mapped state must exist in the PDF
            for state in list((ov.get("map") or {}).values()) + list((ov.get("yesno") or {}).values()):
                if state not in states:
                    raise CatalogError(f"{where}.{name}: option state {state!r} not in PDF ({sorted(states)})")
        elif ov.get("yesno"):
            raise CatalogError(f"{where}.{name}: yesno on a field without options")
        if ov.get("policy") and ov["policy"] not in POLICIES:
            raise CatalogError(f"{where}.{name}: unknown policy {ov['policy']}")
        if ov.get("continues_in") and ov["continues_in"] not in pdf_fields:
            raise CatalogError(f"{where}.{name}: continues_in names unknown field {ov['continues_in']}")

    # --- assign every PDF field to exactly one section --------------------
    sections_raw = detail.get("sections") or []
    assigned: dict[str, str] = {}
    for sec in sections_raw:
        for name in sec.get("fields") or []:
            if name not in pdf_fields:
                raise CatalogError(f"{where}: section {sec['id']} lists unknown field {name!r}")
            if name in assigned:
                raise CatalogError(f"{where}: field {name!r} in sections {assigned[name]} and {sec['id']}")
            assigned[name] = sec["id"]
    for sec in sections_raw:
        if sec.get("match"):
            rx = re.compile(sec["match"])
            for name in pdf_fields:
                if name not in assigned and rx.search(name):
                    assigned[name] = sec["id"]
    for sec in sections_raw:
        for page in sec.get("pages") or []:
            for name, f in pdf_fields.items():
                if name not in assigned and f.pages[0] == page:
                    assigned[name] = sec["id"]
    missing = [n for n in pdf_fields if n not in assigned]
    if missing:
        raise CatalogError(f"{where}: PDF fields not assigned to a section: {missing}")

    sections, fields = [], []
    for sec in sections_raw:
        filled_by = sec.get("filled_by", "applicant")
        subject = sec.get("subject", "applicant")
        if filled_by not in FILLED_BY or subject not in SUBJECTS:
            raise CatalogError(f"{where}: section {sec['id']} has invalid filled_by/subject")
        names = [n for n in pdf_fields if assigned[n] == sec["id"]]
        for name in names:
            f, ov = pdf_fields[name], overrides.get(name, {})
            kind = "date" if ov.get("format") == "date" else f.kind
            if kind in ("choice",) and (ov.get("yesno") or ov.get("map")):
                options = ([{"value": "ja", "label": "Ja", "state": ov["yesno"]["ja"]},
                            {"value": "nein", "label": "Nein", "state": ov["yesno"]["nein"]}] if ov.get("yesno") else
                           [{"value": "andere" if v == "*" else v,
                             "label": (ov.get("labels") or {}).get(s) or next(
                                 (_option_label(f, o.state, o.label) for o in f.options if o.state == s), s),
                             "state": s, **({"wildcard": True} if v == "*" else {})}
                            for v, s in ov["map"].items()])
            else:
                options = [{"value": o.state, "label": (ov.get("labels") or {}).get(o.state) or _option_label(f, o.state, o.label),
                            "state": o.state} for o in f.options] if f.is_choice else []
            if f.kind == "signature":
                policy = "signature_only"
            elif filled_by != "applicant":
                policy = "institution_only"
            else:
                policy = ov.get("policy") or ("auto" if (ov.get("key") or ov.get("compose")) and not ov.get("health") else "confirm")
            fields.append({
                "field_id": name,
                "label": ov.get("label") or f.tooltip or name,
                "page": f.pages[0],
                "type": kind,
                "options": options,
                "required": bool(ov.get("required")) and policy in ("auto", "confirm"),
                "key": ov.get("key"),
                "compose": ov.get("compose"),
                "format": ov.get("format"),
                "skip_values": ov.get("skip_values") or [],
                "continues_in": ov.get("continues_in"),
                "policy": policy,
                "health_related": bool(ov.get("health")),
                "subject": subject,
                "section_id": sec["id"],
                "ask": ov.get("ask"),
                "max_length": f.max_length,
                "checkbox": f.kind == "checkbox",
                "on_state": f.options[0].state if f.kind == "checkbox" and f.options else None,
            })
        sections.append({"section_id": sec["id"], "title": sec["title"], "filled_by": filled_by, "subject": subject,
                         "field_count": len(names), **({"condition": sec["condition"]} if sec.get("condition") else {})})

    submission = detail.get("submission") or {"channels": []}
    if set(submission.get("channels", [])) - CHANNELS:
        raise CatalogError(f"{where}: unknown submission channels")
    if spec["authority"] not in AUTHORITIES:
        raise CatalogError(f"{where}: unknown authority {spec['authority']}")
    return {
        "form_id": form_id, "title": spec["title"], "file": spec["file"], "authority": spec["authority"],
        "region": spec.get("region", "at"), "purpose": " ".join(detail.get("purpose", "").split()),
        "benefit_ids": detail.get("benefit_ids", []), "submission": submission,
        "attachments": detail.get("attachments", []), "notes": detail.get("notes", []),
        "page_count": page_count,
        "sections": sections, "fields": fields,
    }


def load_registry(catalog_dir: Path, data_dir: Path) -> dict[str, dict]:
    from ..sources.pdfs import resolve_path

    forms = {}
    for spec in load_yaml(catalog_dir / "forms.yaml"):
        detail_path = catalog_dir / "forms" / f"{spec['form_id']}.yaml"
        if not detail_path.exists():
            raise CatalogError(f"missing {detail_path}")
        detail = yaml.safe_load(detail_path.read_text(encoding="utf-8"))
        forms[spec["form_id"]] = load_form(spec, detail, resolve_path(data_dir, spec["file"]))
    return forms
