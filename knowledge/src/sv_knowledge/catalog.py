"""Curated catalogue (benefits, form registry): loading, strict reference
resolution and conversion into searchable units.

A benefit entry is only accepted when every reference resolves to an indexed
legal unit, PDF page or registered form, so `get_benefit` never cites
something that does not exist.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from .model import Unit

BENEFIT_CATEGORIES = {
    "vorsorge_praevention", "gesundheitsfoerderung", "behandlung_reha_nachsorge", "pflege_unterstuetzung",
    "soziale_finanzielle_unterstuetzung", "organisation_administration",
}
LIFE_SITUATIONS = {
    "pflegebedarf", "nach_krankenhausaufenthalt", "kind_familie", "schwangerschaft", "gesundheit_vorsorge",
    "chronische_erkrankung", "arbeitsunfall", "geringes_einkommen", "angehoerige_unterstuetzen",
}
AUTHORITIES = {
    "oegk", "svs", "bvaeb", "pva", "auva", "fsw", "ams", "sozialministeriumservice", "finanzamt", "land",
    "gemeinde", "krankenanstalt", "aerztin_arzt",
}
REQUIRED = ("benefit_id", "name", "category", "life_situations", "summary", "key_conditions", "responsible",
            "how_to_apply", "forms", "required_documents", "legal_basis", "as_of")


class CatalogError(ValueError):
    pass


def load_yaml(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(data, list):
        raise CatalogError(f"{path.name}: expected a list")
    return data


class RefResolver:
    """Resolves catalogue references against the knowledge DB."""

    def __init__(self, units: dict[str, tuple[str, str]], forms: dict[str, dict]):
        self.units = units  # unit_key -> (citation, source_type)
        self.forms = forms

    def resolve(self, ref: dict, where: str) -> dict:
        if "law" in ref:
            unit = ref.get("unit", "PARA")
            number = str(ref["number"])
            key = f"law:{ref['law']}:{unit}:{number}"
            if key not in self.units:
                raise CatalogError(f"{where}: unresolved legal reference {key}")
            return {"citation": ref.get("cite") or self.units[key][0],
                    "read": {"tool": "read_law_section", "args": {"law_id": ref["law"], "unit": unit, "number": number}}}
        if "source" in ref:
            key = f"page:{ref['source']}:{int(ref['page'])}"
            if key not in self.units:
                raise CatalogError(f"{where}: unresolved page reference {key}")
            return {"citation": self.units[key][0],
                    "read": {"tool": "read_source_page", "args": {"source_id": ref["source"], "page": int(ref["page"])}}}
        if "form" in ref:
            form = self.forms.get(ref["form"])
            if not form:
                raise CatalogError(f"{where}: unknown form {ref['form']}")
            page = ref.get("page")
            return {"citation": f"{form['title']}" + (f", S. {page}" if page else ""),
                    "read": {"tool": "get_form", "args": {"form_id": ref["form"]}}}
        raise CatalogError(f"{where}: reference needs law/source/form: {ref}")


def resolve_benefit(raw: dict, resolver: RefResolver) -> dict:
    bid = raw.get("benefit_id", "?")
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise CatalogError(f"{bid}: missing fields {missing}")
    if raw["category"] not in BENEFIT_CATEGORIES:
        raise CatalogError(f"{bid}: unknown category {raw['category']}")
    if set(raw["life_situations"]) - LIFE_SITUATIONS:
        raise CatalogError(f"{bid}: unknown life situations {set(raw['life_situations']) - LIFE_SITUATIONS}")
    for r in raw["responsible"]:
        if r["authority"] not in AUTHORITIES:
            raise CatalogError(f"{bid}: unknown authority {r['authority']}")
    for f in raw["forms"]:
        if f not in resolver.forms:
            raise CatalogError(f"{bid}: unknown form {f}")

    def conds(items, field):
        out = []
        for i, c in enumerate(items or []):
            item = {"text": c["text"].strip()}
            if c.get("basis"):
                item["basis"] = resolver.resolve(c["basis"], f"{bid}.{field}[{i}]")
            out.append(item)
        return out

    for field in ("responsible_basis", "how_to_apply_basis", "required_documents_basis"):
        if raw.get(field):
            resolver.resolve(raw[field], f"{bid}.{field}")  # validated; surfaced via legal_basis/sources

    amounts = []
    for i, a in enumerate(raw.get("amounts") or []):
        item = {"label": a["label"], "value": str(a["value"]), "as_of": str(a["as_of"])}
        if a.get("basis"):
            item["basis"] = resolver.resolve(a["basis"], f"{bid}.amounts[{i}]")
        amounts.append(item)

    return {
        "benefit_id": bid,
        "name": raw["name"],
        "category": raw["category"],
        "life_situations": list(raw["life_situations"]),
        "regions": list(raw.get("regions") or ["at"]),
        "insurers": list(raw.get("insurers") or []),
        "summary": " ".join(raw["summary"].split()),
        "key_conditions": conds(raw["key_conditions"], "key_conditions"),
        "responsible": [{"authority": r["authority"], "applies_when": r["applies_when"].strip()} for r in raw["responsible"]],
        "how_to_apply": [s.strip() for s in raw["how_to_apply"]],
        "forms": list(raw["forms"]),
        "required_documents": [s.strip() for s in raw["required_documents"]],
        "legal_basis": [resolver.resolve(r, f"{bid}.legal_basis[{i}]") for i, r in enumerate(raw["legal_basis"])],
        "conditions": conds(raw.get("conditions"), "conditions"),
        "amounts": amounts,
        "related_benefits": list(raw.get("related_benefits") or []),
        "sources": [resolver.resolve(r, f"{bid}.sources[{i}]") for i, r in enumerate(raw.get("sources") or [])],
        "unknowns": [s.strip() for s in raw.get("unknowns") or []],
        "search_phrases": [s.strip() for s in raw.get("search_phrases") or []],
        "as_of": str(raw["as_of"]),
    }


def load_benefits(catalog_dir: Path, resolver: RefResolver) -> list[dict]:
    raws = load_yaml(catalog_dir / "benefits.yaml")
    ids = [r.get("benefit_id") for r in raws]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise CatalogError(f"duplicate benefit ids: {dupes}")
    benefits = [resolve_benefit(r, resolver) for r in raws]
    known = set(ids)
    for b in benefits:
        unknown = set(b["related_benefits"]) - known
        if unknown:
            raise CatalogError(f"{b['benefit_id']}: unknown related benefits {unknown}")
    return benefits


def load_forms(catalog_dir: Path) -> dict[str, dict]:
    return {f["form_id"]: f for f in load_yaml(catalog_dir / "forms.yaml")}


def benefit_unit(b: dict) -> Unit:
    """Searchable text of a benefit: what it is, conditions, how to apply."""
    lines = [f"{b['name']}: {b['summary']}"]
    lines += [f"Voraussetzung: {c['text']}" for c in b["key_conditions"] + b["conditions"]]
    lines += [f"Zuständig: {r['applies_when']}" for r in b["responsible"]]
    lines += [f"Schritt: {s}" for s in b["how_to_apply"]]
    lines += [f"Unterlage: {s}" for s in b["required_documents"]]
    lines += [f"Typisches Anliegen: {s}" for s in b.get("search_phrases", [])]
    text = "\n".join(lines)
    blocks, pos = [], 0
    for ln in lines:
        blocks.append((pos, pos + len(ln)))
        pos += len(ln) + 1
    return Unit(
        unit_key=f"benefit:{b['benefit_id']}", source_type="benefit", source_id="catalog",
        unit="ENTRY", number=b["benefit_id"], citation=f"SV-Lotse Leistungskatalog: {b['name']}",
        title=b["name"], text=text, blocks=blocks, in_force_from=b["as_of"],
        region=b["regions"][0] if len(b["regions"]) == 1 else "at", insurers=b["insurers"],
        sort_key=f"ENTRY:{b['benefit_id']}", extra={"category": b["category"]},
    )


def form_unit(form: dict, benefit_names: dict[str, str]) -> Unit:
    """Searchable description of a form: what it is for, sections, attachments."""
    lines = [f"{form['title']}: {form['purpose']}"]
    lines += [f"Für die Leistung: {benefit_names[b]}" for b in form["benefit_ids"] if b in benefit_names]
    lines += [f"Abschnitt: {s['title']}" + (" (von Ärztin/Arzt bzw. Einrichtung auszufüllen)" if s["filled_by"] != "applicant" else "")
              for s in form["sections"]]
    lines += [f"Beilage: {a}" for a in form["attachments"]]
    lines += [f"Hinweis: {n}" for n in form.get("notes", [])]
    text = "\n".join(lines)
    blocks, pos = [], 0
    for ln in lines:
        blocks.append((pos, pos + len(ln)))
        pos += len(ln) + 1
    return Unit(
        unit_key=f"form:{form['form_id']}", source_type="form", source_id="forms", unit="ENTRY",
        number=form["form_id"], citation=f"Formular: {form['title']}", title=form["title"], text=text, blocks=blocks,
        region=form["region"], insurers=[], sort_key=f"ENTRY:{form['form_id']}",
    )
