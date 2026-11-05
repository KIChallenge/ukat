"""list_forms, get_form, prefill_form."""

from __future__ import annotations

import re

from ..forms import pdf, prefill
from .core import ToolError, encoded_size

FORMAT_HINTS = {"date": "TT.MM.JJJJ (als YYYY-MM-DD übergeben)", "person.svnr": "10 Ziffern",
                "bank.iban": "IBAN ohne Leerzeichen", "address.postal_code": "4 Ziffern"}


def _form(svc, form_id: str) -> dict:
    form = svc.form_registry.get(form_id)
    if form is None:
        raise ToolError("not_found", f"Unknown form_id '{form_id}'. Use list_forms.")
    return form


def _card(form: dict) -> dict:
    return {
        "form_id": form["form_id"], "title": form["title"], "authority": form["authority"],
        "purpose": form["purpose"][:300], "benefit_ids": form["benefit_ids"], "region": form["region"],
        "page_count": form["page_count"], "field_count": len(form["fields"]),
        "filled_by": list(dict.fromkeys(s["filled_by"] for s in form["sections"])),
    }


def list_forms(svc, req: dict) -> dict:
    forms = [f for f in svc.form_registry.values()
             if (not req.get("benefit_id") or req["benefit_id"] in f["benefit_ids"])
             and (not req.get("authority") or f["authority"] == req["authority"])]
    return {"forms": [_card(f) for f in forms]}


def _field_view(f: dict) -> dict:
    out = {"field_id": f["field_id"], "label": f["label"], "page": f["page"], "type": f["type"],
           "required": f["required"], "fill_policy": f["policy"], "subject": f["subject"],
           "health_related": f["health_related"]}
    if f["options"]:
        out["options"] = [{"value": o["value"], "label": o["label"]} for o in f["options"]]
    if f.get("key"):
        out["canonical_key"] = f["key"]
    hint = FORMAT_HINTS.get(f.get("key") or "") or FORMAT_HINTS.get(f["type"])
    if hint:
        out["format_hint"] = hint
    if f.get("max_length"):
        out["max_length"] = f["max_length"]
    return out


def get_form(svc, req: dict) -> dict:
    form = _form(svc, req["form_id"])
    view = req.get("view", "summary")
    out = {"form_id": form["form_id"], "title": form["title"], "view": view}
    if view == "summary":
        sub = dict(form["submission"])
        out.update({"authority": form["authority"], "purpose": form["purpose"], "submission": sub,
                    "attachments": form["attachments"],
                    "sections": [{k: s[k] for k in ("section_id", "title", "filled_by", "subject", "field_count", "condition") if k in s}
                                 for s in form["sections"]]})
        return out
    section = next((s for s in form["sections"] if s["section_id"] == req["section_id"]), None)
    if section is None:
        raise ToolError("not_found", f"Section '{req['section_id']}' does not exist; see get_form view=summary.")
    fields = [_field_view(f) for f in form["fields"] if f["section_id"] == section["section_id"]]
    offset = req.get("field_offset", 0)
    page = fields[offset:]
    out.update({"section_id": section["section_id"], "fields": page, "next_field_offset": None})
    while page and encoded_size(out) > svc.settings.tool_output_budget:
        page = page[:-1]
        out.update({"fields": page, "next_field_offset": offset + len(page)})
    return out


def _filename(form: dict, persons: dict) -> str:
    name = persons.get("applicant", {}).get("person.family_name") or "Entwurf"
    safe = re.sub(r"[^\w-]+", "_", f"{form['form_id']}_{name}").strip("_")
    return f"{safe}_Entwurf.pdf"


def prefill_form(svc, req: dict, session: str | None) -> dict:
    if not session:
        raise ToolError("invalid_arguments", "prefill_form requires a session (signed-in context).")
    form = _form(svc, req["form_id"])
    stored = {"key_values": [], "field_values": [], "has_representative": False}
    if req.get("draft_id"):
        draft = svc.private.get_draft(session, req["draft_id"])
        if draft is None or draft["form_id"] != form["form_id"]:
            raise ToolError("not_found", f"Unknown draft '{req['draft_id']}' for this form.")
        stored = draft["inputs"]

    # merge new values over stored ones (latest statement per target wins)
    key_values = {(kv["subject"], kv["key"]): kv for kv in stored["key_values"]}
    field_values = {fv["field_id"]: fv for fv in stored["field_values"]}
    for v in req.get("values", []):
        if "key" in v:
            key_values[(v.get("subject", "applicant"), v["key"])] = {
                "key": v["key"], "value": v["value"], "origin": v["origin"], "subject": v.get("subject", "applicant")}
        else:
            field_values[v["field_id"]] = {"field_id": v["field_id"], "value": v["value"], "origin": v["origin"]}
    has_rep = stored["has_representative"] or "representative_person_id" in req or any(
        s == "representative" for s, _ in key_values)
    inputs = {"key_values": list(key_values.values()), "field_values": list(field_values.values()), "has_representative": has_rep}

    result = prefill.run(form, inputs["key_values"], inputs["field_values"], has_rep)
    persons = {"applicant": {kv["key"]: kv["value"] for kv in inputs["key_values"] if kv["subject"] == "applicant"}}
    data = pdf.fill(svc.form_template(form["form_id"]), result.pdf_values)
    saved = svc.private.save_draft(session, form["form_id"], inputs, _filename(form, persons), data, req.get("draft_id"))

    others = [{"section_id": s["section_id"], "title": s["title"], "filled_by": s["filled_by"]}
              for s in form["sections"] if s["filled_by"] != "applicant"]
    out = {
        "draft_id": saved["draft_id"], "revision": saved["revision"], "form_id": form["form_id"],
        "status": "ready_for_review" if not result.missing else "incomplete",
        "filled": result.filled, "missing_required": result.missing, "needs_confirmation": result.needs_confirmation,
        "conflicts": [], "rejected": result.rejected, "left_for_others": others,
        "file": {"file_ref": saved["file_ref"], "filename": _filename(form, persons), "bytes": len(data)},
    }
    # keep the response within budget: long filled lists are the first to shrink
    while out["filled"] and encoded_size(out) > svc.settings.tool_output_budget:
        out["filled"] = out["filled"][:-1]
    return out
