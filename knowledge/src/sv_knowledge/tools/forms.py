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


def _resolve(svc, session: str, inputs: dict, rejected: list[dict]) -> tuple[list[dict], dict]:
    """Candidates per (subject, key) from statements, profile and documents → one value or a conflict.
    Precedence: user_stated > profile > document; profile vs document disagreement = conflict."""
    from ..forms.values import InvalidValue, normalize
    from .personal import evidence_ok

    cands: dict[tuple[str, str], dict[str, object]] = {}

    def add(subject, key, origin, value):
        try:
            value = normalize(key, value)
        except InvalidValue:
            return
        cands.setdefault((subject, key), {}).setdefault(origin, value)

    for v in inputs["key_values"]:
        if v["origin"] == "document":
            if not evidence_ok(svc, session, v["evidence"], v["key"], v["value"]):
                rejected.append({"key": v["key"], "code": "evidence_not_found",
                                 "message": "The quote does not occur on that page of one of your documents."})
                continue
        cands.setdefault((v["subject"], v["key"]), {})[v["origin"]] = v["value"]  # latest statement wins
    if inputs["use_profile"]:
        for subject, pid in (("applicant", inputs["applicant_person_id"]), ("representative", inputs["representative_person_id"])):
            if pid:
                for key, value in svc.private.profile_values(session, pid).items():
                    add(subject, key, "profile", value)
    for doc_id in inputs["document_ids"]:
        doc = svc.private.document(session, doc_id)
        for f in doc["facts"] if doc else []:
            if f["type"] == "identity":
                add("applicant", f["key"], "document", f["value"])

    resolved, conflicts = [], {}
    for (subject, key), by_origin in cands.items():
        if "user_stated" in by_origin:
            resolved.append({"subject": subject, "key": key, "value": by_origin["user_stated"], "origin": "user_stated"})
        elif "profile" in by_origin and "document" in by_origin and str(by_origin["profile"]) != str(by_origin["document"]):
            conflicts[(subject, key)] = [{"value": by_origin["profile"], "origin": "profile"},
                                         {"value": by_origin["document"], "origin": "document"}]
        else:
            origin = "profile" if "profile" in by_origin else "document"
            resolved.append({"subject": subject, "key": key, "value": by_origin[origin], "origin": origin})
    return resolved, conflicts


def prefill_form(svc, req: dict, session: str | None) -> dict:
    if not session:
        raise ToolError("invalid_arguments", "prefill_form requires a session (signed-in context).")
    form = _form(svc, req["form_id"])
    stored = {"key_values": [], "field_values": [], "use_profile": True, "applicant_person_id": "self",
              "representative_person_id": None, "document_ids": []}
    if req.get("draft_id"):
        draft = svc.private.get_draft(session, req["draft_id"])
        if draft is None or draft["form_id"] != form["form_id"]:
            raise ToolError("not_found", f"Unknown draft '{req['draft_id']}' for this form.")
        stored.update(draft["inputs"])

    # merge new statements over stored ones (latest statement per target wins)
    key_values = {(kv["subject"], kv["key"], kv["origin"]): kv for kv in stored["key_values"]}
    field_values = {fv["field_id"]: fv for fv in stored["field_values"]}
    for v in req.get("values", []):
        if "key" in v:
            item = {"key": v["key"], "value": v["value"], "origin": v["origin"], "subject": v.get("subject", "applicant")}
            if v.get("evidence"):
                item["evidence"] = v["evidence"]
            key_values[(item["subject"], item["key"], item["origin"])] = item
        else:
            field_values[v["field_id"]] = {k: v[k] for k in ("field_id", "value", "origin", "evidence") if k in v}
    inputs = {
        "key_values": list(key_values.values()), "field_values": list(field_values.values()),
        "use_profile": req.get("use_profile", stored["use_profile"]),
        "applicant_person_id": req.get("applicant_person_id", stored["applicant_person_id"]),
        "representative_person_id": req.get("representative_person_id", stored["representative_person_id"]),
        "document_ids": list(dict.fromkeys([*stored["document_ids"], *req.get("document_ids", [])])),
    }
    for pid in (inputs["applicant_person_id"], inputs["representative_person_id"]):
        if pid and not svc.private.person_exists(session, pid):
            raise ToolError("not_found", f"Unknown person '{pid}'.")
    for doc_id in inputs["document_ids"]:
        doc = svc.private.document(session, doc_id)
        if doc is None or doc["status"] != "ready":
            raise ToolError("not_found", f"Unknown or unprocessed document '{doc_id}'.")

    from ..documents.extract import value_in_quote
    from .personal import evidence_ok

    rejected: list[dict] = []
    resolved, conflicts = _resolve(svc, session, inputs, rejected)
    checked_fields = []
    for fv in inputs["field_values"]:
        if fv["origin"] == "document" and not (fv.get("evidence") and evidence_ok(svc, session, fv["evidence"])
                                               and value_in_quote(None, fv["value"], fv["evidence"]["quote"])):
            rejected.append({"field_id": fv["field_id"], "code": "evidence_not_found",
                             "message": "The value is not contained in a quote from one of your documents."})
            continue
        checked_fields.append(fv)
    has_rep = bool(inputs["representative_person_id"]) or any(kv["subject"] == "representative" for kv in resolved)

    result = prefill.run(form, resolved, checked_fields, has_rep)
    conflict_items, seen = [], set()
    for (subject, key), candidates in conflicts.items():
        for f in form["fields"]:
            uses = f.get("key") == key or ("{" + key + "}" in (f.get("compose") or ""))
            if f["subject"] == subject and uses and f["field_id"] not in seen and f["field_id"] not in result.pdf_values:
                seen.add(f["field_id"])
                conflict_items.append({"field_id": f["field_id"], "label": f["label"], "candidates": candidates})
                result.missing = [m for m in result.missing if m["field_id"] != f["field_id"]]

    persons = {"applicant": {kv["key"]: kv["value"] for kv in resolved if kv["subject"] == "applicant"}}
    data = pdf.fill(svc.form_template(form["form_id"]), result.pdf_values)
    saved = svc.private.save_draft(session, form["form_id"], inputs, _filename(form, persons), data, req.get("draft_id"))

    others = [{"section_id": s["section_id"], "title": s["title"], "filled_by": s["filled_by"]}
              for s in form["sections"] if s["filled_by"] != "applicant"]
    out = {
        "draft_id": saved["draft_id"], "revision": saved["revision"], "form_id": form["form_id"],
        "status": "ready_for_review" if not result.missing and not conflict_items else "incomplete",
        "filled": result.filled, "missing_required": result.missing, "needs_confirmation": result.needs_confirmation,
        "conflicts": conflict_items, "rejected": rejected + result.rejected, "left_for_others": others,
        "file": {"file_ref": saved["file_ref"], "filename": _filename(form, persons), "bytes": len(data)},
    }
    while out["filled"] and encoded_size(out) > svc.settings.tool_output_budget:
        out["filled"] = out["filled"][:-1]
    return out
