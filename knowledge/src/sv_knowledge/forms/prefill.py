"""Deterministic prefill: canonical values + explicit field values → field values.

Never guesses: a field gets a value only from (1) a value the user stated for a
canonical key, (2) a value the user stated for that field, or (3) a
deterministic composition of stated values. Physician/institution fields and
signatures are never filled; health-related fields only take the user's own
explicit statement for that field.
"""

from __future__ import annotations

import datetime as dt
import re

from .values import InvalidValue, normalize, render, render_date

_OPTIONAL = re.compile(r"\[([^\[\]]*)\]")
_PLACEHOLDER = re.compile(r"\{([a-z_.]+)\}")


def compose(template: str, values: dict) -> str | None:
    """`{key}` placeholders; `[...]` segments vanish when one of their keys is missing."""
    def lookup(key):
        if key == "today":
            return dt.date.today().strftime("%d.%m.%Y")
        v = values.get(key)
        return None if v in (None, "") else render(key, v)

    def optional(m):
        seg = m.group(1)
        keys = _PLACEHOLDER.findall(seg)
        if any(lookup(k) is None for k in keys):
            return ""
        return _PLACEHOLDER.sub(lambda p: lookup(p.group(1)), seg)

    text = _OPTIONAL.sub(optional, template)
    keys = _PLACEHOLDER.findall(text)
    if any(lookup(k) is None for k in keys):
        return None
    return _PLACEHOLDER.sub(lambda p: lookup(p.group(1)), text).strip()


def _split(text: str, limit: int) -> tuple[str, str]:
    if len(text) <= limit:
        return text, ""
    cut = text.rfind(" ", 0, limit + 1)
    cut = cut if cut > limit // 2 else limit
    return text[:cut].rstrip(), text[cut:].lstrip()


class PrefillResult:
    def __init__(self):
        self.pdf_values: dict[str, str | bool] = {}
        self.filled: list[dict] = []
        self.missing: list[dict] = []
        self.needs_confirmation: list[dict] = []
        self.rejected: list[dict] = []


def _reject(res: PrefillResult, code: str, message: str, key=None, field_id=None):
    item = {"code": code, "message": message[:300]}
    if key:
        item["key"] = key
    if field_id:
        item["field_id"] = field_id
    res.rejected.append(item)


def _choice_state(field: dict, value) -> str | None:
    """Map a canonical/explicit value to an option state."""
    if isinstance(value, bool):
        value = "ja" if value else "nein"
    for o in field["options"]:
        if str(value) == o["value"] or str(value).casefold() == o["label"].casefold():
            return o["state"]
    wildcard = next((o for o in field["options"] if o.get("wildcard")), None)
    return wildcard["state"] if wildcard and field.get("key") else None


def _display(field: dict, state: str) -> str:
    return next((o["label"] for o in field["options"] if o["state"] == state), state)


def run(form: dict, key_values: list[dict], field_values: list[dict], has_representative: bool) -> PrefillResult:
    """key_values: [{key, value, subject, origin}]; field_values: [{field_id, value, origin}]"""
    res = PrefillResult()
    fields = {f["field_id"]: f for f in form["fields"]}

    # key_values are already resolved and verified upstream (origin: user_stated | profile | document)
    persons: dict[str, dict] = {"applicant": {}, "representative": {}}
    origins: dict[tuple[str, str], str] = {}
    for kv in key_values:
        subject = kv.get("subject", "applicant")
        try:
            persons[subject][kv["key"]] = normalize(kv["key"], kv["value"])
            origins[(subject, kv["key"])] = kv["origin"]
        except InvalidValue as e:
            _reject(res, "invalid_value", f"{kv['key']}: {e}", key=kv["key"])

    explicit: dict[str, object] = {}
    for fv in field_values:
        f = fields.get(fv["field_id"])
        if f is None:
            _reject(res, "unknown_field", f"Field {fv['field_id']!r} does not exist in this form.", field_id=fv["field_id"])
        elif f["policy"] == "institution_only":
            _reject(res, "institution_only", "This field is completed by the physician or institution.", field_id=f["field_id"])
        elif f["policy"] == "signature_only":
            _reject(res, "signature_only", "Signatures are never filled in.", field_id=f["field_id"])
        elif fv["origin"] != "user_stated" and f["health_related"]:
            _reject(res, "not_applicable", "Health-related fields take only the user's own statement.", field_id=f["field_id"])
        else:
            explicit[f["field_id"]] = (fv["value"], fv["origin"])  # document values were verified upstream

    continuation_owner = {f["continues_in"]: f["field_id"] for f in form["fields"] if f.get("continues_in")}

    for f in form["fields"]:
        fid = f["field_id"]
        if f["policy"] in ("institution_only", "signature_only") or fid in res.pdf_values:
            continue
        subject = f["subject"] if f["subject"] in persons else None
        value, origin, provenance = None, None, None
        if fid in explicit:
            value, origin = explicit[fid]
        elif subject and f.get("key") and not f["health_related"]:
            v = persons[subject].get(f["key"])
            if v is not None and str(v) not in f.get("skip_values", []):
                value, origin = v, origins[(subject, f["key"])]
        if value is None and f.get("compose") and (subject or "{today}" == f["compose"]):
            composed = compose(f["compose"], persons.get(subject or "applicant", {}))
            if composed and (f["compose"] == "{today}" or persons.get(subject or "applicant")):
                value, origin = composed, "derived"
                # A composition of document values keeps that provenance (the user confirms it like the parts).
                used = {origins.get((subject or "applicant", k)) for k in _PLACEHOLDER.findall(f["compose"])}
                provenance = "document" if "document" in used else "derived"

        if value is None:
            owner = continuation_owner.get(fid)
            required_here = f["required"] and (f["subject"] == "applicant" or (f["subject"] == "representative" and has_representative))
            if required_here and not owner:
                item = {"field_id": fid, "label": f["label"],
                        "ask": f.get("ask") or f"Bitte geben Sie an: {f['label']}."}
                key = f.get("key") or next(iter(_PLACEHOLDER.findall(f.get("compose") or "")), None)
                if key and key != "today":
                    item["canonical_key"] = key
                res.missing.append(item)
            continue

        # --- render into the PDF's representation ------------------------------
        try:
            if f["type"] == "choice":
                state = _choice_state(f, value)
                if state is None:
                    raise InvalidValue(f"expected one of {[o['value'] for o in f['options']]}")
                pdf_value, shown = state, _display(f, state)
            elif f["type"] == "checkbox":
                if isinstance(value, str) and value.casefold() in ("ja", "nein", "true", "false"):
                    value = value.casefold() in ("ja", "true")
                if not isinstance(value, bool):
                    raise InvalidValue("expected true or false")
                pdf_value, shown = value, value
            elif f["type"] == "date" and origin != "derived":
                pdf_value = shown = render_date(str(value)) if f.get("key") is None else render(f["key"], value)
            elif f.get("format") == "year":
                pdf_value = shown = str(value)[:4]
            elif f.get("key") and origin != "derived" and fid not in explicit:
                pdf_value = shown = render(f["key"], value)
            else:
                pdf_value = shown = str(value)
            if isinstance(pdf_value, str) and f.get("max_length") and len(pdf_value) > f["max_length"]:
                if f.get("continues_in"):
                    nxt = fields[f["continues_in"]]
                    first, rest = _split(pdf_value, f["max_length"])
                    if nxt.get("max_length") and len(rest) > nxt["max_length"]:
                        raise InvalidValue(f"too long: at most {f['max_length'] + nxt['max_length']} characters")
                    pdf_value = shown = first
                    if rest:
                        res.pdf_values[nxt["field_id"]] = rest
                        res.filled.append({"field_id": nxt["field_id"], "label": nxt["label"], "value": rest, "origin": provenance or origin})
                else:
                    raise InvalidValue(f"too long: at most {f['max_length']} characters")
        except InvalidValue as e:
            _reject(res, "invalid_value", f"{f['label']}: {e}", field_id=fid)
            if f["required"] and f["subject"] == "applicant":
                res.missing.append({"field_id": fid, "label": f["label"], "ask": f.get("ask") or f"Bitte geben Sie an: {f['label']}."})
            continue

        res.pdf_values[fid] = pdf_value
        origin = provenance or origin
        entry = {"field_id": fid, "label": f["label"], "value": shown, "origin": origin}
        if f["policy"] == "confirm" and origin in ("derived", "profile", "document"):
            res.needs_confirmation.append(entry)
        else:
            res.filled.append(entry)
    return res
