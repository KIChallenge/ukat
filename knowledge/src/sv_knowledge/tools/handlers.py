"""Readers, source inventory, benefit catalogue and EKO lookup."""

from __future__ import annotations

import json
import re

from ..sources.eko import SPECIALIST_NOTE, code_text
from ..sparse import fold
from .core import ToolError, encoded_size, window

# ---------------------------------------------------------------- readers


def _law_id(svc, raw: str) -> str:
    if raw in svc.laws:
        return raw
    by_abbr = svc.law_by_abbreviation.get(raw.casefold()) or svc.law_by_abbreviation.get(raw.replace("_", " ").casefold())
    if by_abbr:
        return by_abbr
    raise ToolError("not_found", f"Unknown law '{raw}'. Use the law_id from search results or list_sources.")


def _neighbours(svc, law_id: str, sort_key: str) -> tuple[dict | None, dict | None]:
    def ref(row):
        if row is None:
            return None
        return {"tool": "read_law_section", "args": {"law_id": law_id, "unit": row["unit"], "number": row["number"]}}

    prev = svc.conn.execute(
        "SELECT unit, number FROM units WHERE source_id=? AND source_type='law' AND sort_key<? ORDER BY sort_key DESC LIMIT 1",
        (law_id, sort_key)).fetchone()
    nxt = svc.conn.execute(
        "SELECT unit, number FROM units WHERE source_id=? AND source_type='law' AND sort_key>? ORDER BY sort_key LIMIT 1",
        (law_id, sort_key)).fetchone()
    return ref(prev), ref(nxt)


def read_law_section(svc, req: dict) -> dict:
    law_id = _law_id(svc, req["law_id"])
    unit_name = req.get("unit", "PARA")
    number = req["number"]
    unit = svc.unit(f"law:{law_id}:{unit_name}:{number}")
    if unit is None:
        raise ToolError("not_found", f"{law_id} has no {unit_name} {number}.")
    w = window(unit["text"], req.get("offset", 0), req.get("limit", 4000))
    refs, seen = [], set()
    for r in svc.conn.execute("SELECT label, resolved_unit_key FROM refs WHERE unit_key=? AND resolved_unit_key IS NOT NULL",
                              (unit["unit_key"],)):
        key = r["resolved_unit_key"]
        if key in seen or key == unit["unit_key"]:
            continue
        seen.add(key)
        target = svc.unit(key)
        refs.append({"citation": target["citation"],
                     "read": {"tool": "read_law_section",
                              "args": {"law_id": target["source_id"], "unit": target["unit"], "number": target["number"]}}})
        if len(refs) == 20:
            break
    prev, nxt = _neighbours(svc, law_id, unit["sort_key"])
    out = {
        "law_id": law_id,
        "law_title": svc.laws[law_id]["title"],
        "citation": unit["citation"],
        "heading": unit["heading"],
        "in_force_from": unit["in_force_from"] or "",
        "tier": unit["tier"],
        **w,
        "references": refs,
    }
    if unit["published_in"]:
        out["published_in"] = unit["published_in"]
    if prev:
        out["previous"] = prev
    if nxt:
        out["next"] = nxt
    return out


def read_source_page(svc, req: dict) -> dict:
    source = svc.sources.get(req["source_id"])
    if source is None:
        raise ToolError("not_found", f"Unknown source '{req['source_id']}'.")
    unit = svc.unit(f"page:{source['source_id']}:{req['page']}")
    if unit is None:
        raise ToolError("not_found", f"{source['source_id']} has {source['page_count']} pages; page {req['page']} does not exist.")
    extra = json.loads(unit["extra"])
    out = {
        "source_id": source["source_id"],
        "title": source["title"],
        "page": req["page"],
        "page_count": source["page_count"],
        "as_of": source["as_of"],
        **window(unit["text"], req.get("offset", 0), req.get("limit", 4000)),
    }
    if extra.get("printed_pages"):
        out["printed_pages"] = extra["printed_pages"]
    return out


# ---------------------------------------------------------------- sources


def list_sources(svc, req: dict) -> dict:
    st, tier = req.get("source_type"), req.get("tier")
    rows: list[dict] = []
    if st in (None, "law"):
        for law in sorted(svc.laws.values(), key=lambda l: ({"core": 0, "context": 1, "specialist": 2}[l["tier"]], l["law_id"])):
            if tier and law["tier"] != tier:
                continue
            newest = svc.conn.execute("SELECT max(in_force_from) FROM units WHERE source_id=? AND source_type='law'",
                                      (law["law_id"],)).fetchone()[0]
            row = {"source_id": law["law_id"], "source_type": "law", "title": law["title"],
                   "abbreviation": law["abbreviation"], "tier": law["tier"], "unit_count": law["unit_count"],
                   "searchable": svc.indexed.get("law", 0) > 0}
            if newest:
                row["as_of"] = newest
            rows.append(row)
    if tier is None:
        if st in (None, "guide", "fee_schedule"):
            for s in svc.sources.values():
                if st in (None, s["source_type"]):
                    rows.append({"source_id": s["source_id"], "source_type": s["source_type"], "title": s["title"],
                                 "abbreviation": s["citation_prefix"], "unit_count": s["page_count"], "as_of": s["as_of"],
                                 "searchable": svc.indexed.get(s["source_type"], 0) > 0})
        if st in (None, "eko"):
            rows.append({"source_id": "eko", "source_type": "eko", "title": "Erstattungskodex (EKO)",
                         "abbreviation": "EKO", "unit_count": len(svc.medications), "as_of": svc.meta.get("eko_as_of", ""),
                         "searchable": svc.indexed.get("eko", 0) > 0})
        if st in (None, "benefit"):
            rows.append({"source_id": "catalog", "source_type": "benefit", "title": "SV-Lotse Leistungskatalog (kuratiert)",
                         "unit_count": len(svc.benefits), "searchable": svc.indexed.get("benefit", 0) > 0})
        if st in (None, "form"):
            rows.append({"source_id": "forms", "source_type": "form", "title": "Formularregister",
                         "unit_count": len(svc.forms), "searchable": svc.indexed.get("form", 0) > 0})
    offset, limit = req.get("offset", 0), req.get("limit", 50)
    return {"total": len(rows), "limit": limit, "offset": offset, "sources": rows[offset:offset + limit]}


# ---------------------------------------------------------------- benefits


def _applies(b: dict, req: dict) -> bool:
    if req.get("category") and b["category"] != req["category"]:
        return False
    if req.get("life_situation") and req["life_situation"] not in b["life_situations"]:
        return False
    if req.get("insurer") and b["insurers"] and req["insurer"] not in b["insurers"]:
        return False
    if req.get("region") and "at" not in b["regions"] and req["region"] not in b["regions"]:
        return False
    return True


def list_benefits(svc, req: dict) -> dict:
    cards = [{
        "benefit_id": b["benefit_id"], "name": b["name"], "category": b["category"],
        "summary": b["summary"] if len(b["summary"]) <= 240 else b["summary"][:237].rsplit(" ", 1)[0] + " …",
        "authorities": list(dict.fromkeys(r["authority"] for r in b["responsible"])),
        "life_situations": b["life_situations"], "has_form": bool(b["forms"]),
    } for b in svc.benefits if _applies(b, req)]
    out = {"benefits": cards, "total": len(cards), "truncated": False}
    while cards and encoded_size(out) > svc.settings.tool_output_budget:
        cards.pop()
        out = {"benefits": cards, "total": out["total"], "truncated": True}
    return out


SUMMARY_FIELDS = ("benefit_id", "name", "category", "summary", "key_conditions", "responsible", "how_to_apply",
                  "forms", "required_documents", "legal_basis", "unknowns", "as_of")
DETAIL_FIELDS = ("conditions", "amounts", "related_benefits", "sources")


def get_benefit(svc, req: dict) -> dict:
    b = svc.benefit_by_id.get(req["benefit_id"])
    if b is None:
        raise ToolError("not_found", f"Unknown benefit_id '{req['benefit_id']}'. Use list_benefits or search_knowledge.")
    view = req.get("view", "summary")
    out = {k: b[k] for k in SUMMARY_FIELDS}
    out["view"] = view
    if view == "details":
        out.update({k: b[k] for k in DETAIL_FIELDS})
    if encoded_size(out) > svc.settings.tool_output_budget:
        raise ToolError("result_budget_exceeded", "The benefit does not fit the output budget; use view=summary.")
    return out


# ---------------------------------------------------------------- EKO


def _restrictions(m: dict) -> list[dict]:
    out = []
    for code in json.loads(m["codes"]):
        if code == "IND" and m["indication_text"]:
            text = m["indication_text"]
        elif code in ("RE1", "RE2") and m["rule_text"]:
            text = f"{code_text(code)} Bestimmte Verwendung: {m['rule_text']}"
        else:
            legend = code_text(code)
            text = legend if legend else "Code ohne Erläuterung in der bereitgestellten EKO-Legende."
            if legend and legend.startswith("Fachgruppe"):
                text = f"{legend} {SPECIALIST_NOTE}"
        out.append({"code": code, "text": text})
    return out


def _approval(m: dict) -> str:
    codes = json.loads(m["codes"])
    if "RE1" in codes:
        return "prior_approval"
    if "RE2" in codes:
        return "subsequent_control"
    if m["box"] == "green":
        return "none_required"
    return "unknown"


def _item(svc, m: dict) -> dict:
    item = {"pharma_nr": m["pharma_nr"], "name": m["name"], "pack_size": m["pack_size"], "box": m["box"],
            "approval": _approval(m), "restrictions": _restrictions(m), "as_of": svc.meta.get("eko_as_of", "")}
    if m["kvp_cents"] is not None:
        item["kvp_eur"] = round(m["kvp_cents"] / 100, 2)
    return item


def lookup_medication(svc, req: dict) -> dict:
    limit = req.get("limit", 5)
    if "pharma_nr" in req:
        matches = [m for m in svc.medications if m["pharma_nr"] == req["pharma_nr"]]
    else:
        tokens = [fold(t) for t in re.findall(r"[\wäöüß]+", req["query"].lower()) if t]
        if not tokens:
            raise ToolError("invalid_arguments", "query: needs at least one word")
        matches = [m for m in svc.medications if all(t in fold(m["name_folded"]) for t in tokens)]
        first = tokens[0]
        matches.sort(key=lambda m: (not fold(m["name_folded"]).startswith(first), len(m["name"]), m["name"], m["pack_size"]))
    items = [_item(svc, m) for m in matches[:limit]]
    out = {"items": items, "total_matches": len(matches), "truncated": False}
    while items and encoded_size(out) > svc.settings.tool_output_budget:
        items.pop()
        out = {"items": items, "total_matches": len(matches), "truncated": True}
    return out
