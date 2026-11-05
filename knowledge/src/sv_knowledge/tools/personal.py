"""get_profile, update_profile, list_documents, extract_document_facts + document upload.

All functions act on the caller's session (set by the backend, never by the
model). Documents are processed by the rule-based extractor and, if
configured, the project's Azure model – never by the embedding provider.
"""

from __future__ import annotations

import logging

from ..documents import extract as doc_extract
from ..documents import verify
from ..forms.values import InvalidValue, normalize
from .core import ToolError, encoded_size

log = logging.getLogger("sv_knowledge.personal")

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
RELATION_LABELS = {"self": "Ich", "mother": "Mutter", "father": "Vater", "parent_in_law": "Schwiegerelternteil",
                   "child": "Kind", "partner": "Partner:in", "sibling": "Geschwister", "grandparent": "Großelternteil",
                   "other_relative": "Angehörige:r", "client": "Klient:in", "other": "Person"}


def require_session(session: str | None) -> str:
    if not session:
        raise ToolError("invalid_arguments", "This tool requires a session (signed-in context).")
    return session


def evidence_ok(svc, session: str, evidence: dict, key: str | None = None, value=None) -> bool:
    """The quote must occur on that page of a document this session owns (and contain the value)."""
    doc = svc.private.document(session, evidence["document_id"])
    if doc is None or doc["status"] != "ready" or not 1 <= evidence["page"] <= len(doc["pages"]):
        return False
    if not verify.quote_on_page(evidence["quote"], doc["pages"][evidence["page"] - 1]):
        return False
    return key is None or doc_extract._value_in_quote(key, value, evidence["quote"])


# ------------------------------------------------------------------ profile


def get_profile(svc, req: dict, session: str | None) -> dict:
    session = require_session(session)
    persons = svc.private.persons(session)
    if req.get("person_id"):
        persons = [p for p in persons if p["person_id"] == req["person_id"]]
        if not persons:
            raise ToolError("not_found", f"Unknown person '{req['person_id']}'.")
    return {"persons": persons}


def update_profile(svc, req: dict, session: str | None) -> dict:
    session = require_session(session)
    if "create_person" in req:
        cp = req["create_person"]
        person_id = svc.private.create_person(session, cp["relationship"],
                                              cp.get("display_name") or RELATION_LABELS[cp["relationship"]])
    else:
        person_id = req["person_id"]
        if not svc.private.person_exists(session, person_id):
            raise ToolError("not_found", f"Unknown person '{person_id}'.")
        svc.private.persons(session)  # make sure "self" exists
    updated, rejected, items = [], [], []
    for v in req.get("values", []):
        key = v["key"]
        try:
            value = normalize(key, v["value"])
        except InvalidValue as e:
            rejected.append({"key": key, "code": "invalid_value", "message": f"{key}: {e}"[:300]})
            continue
        if v["origin"] == "document" and not evidence_ok(svc, session, v["evidence"], key, value):
            rejected.append({"key": key, "code": "evidence_not_found",
                             "message": "The quote does not occur on that page of one of your documents."})
            continue
        items.append((key, value, v["origin"], v.get("evidence")))
        updated.append(key)
    if items:
        svc.private.set_values(session, person_id, items)
    return {"person_id": person_id, "updated": updated, "rejected": rejected}


# ------------------------------------------------------------------ documents


def _doc_entry(d: dict) -> dict:
    status = d["status"]
    entry = {"document_id": d["document_id"], "filename": d["filename"], "document_type": d["document_type"] or "sonstiges",
             "page_count": d["page_count"] or 1, "extraction_status": status, "uploaded_at": d["uploaded_at"]}
    for k in ("issued_at", "issuer", "person_id"):
        if d.get(k):
            entry[k] = d[k]
    return entry


def list_documents(svc, req: dict, session: str | None) -> dict:
    session = require_session(session)
    docs = svc.private.documents(session)
    if req.get("person_id"):
        docs = [d for d in docs if d["person_id"] == req["person_id"]]
    return {"documents": [_doc_entry(d) for d in docs]}


def _compact(fact: dict, limit: int = 160) -> dict:
    """Shorten the evidence quote at a word boundary; a prefix of a verbatim quote stays verbatim."""
    quote = fact["evidence"]["quote"]
    if len(quote) > limit:
        cut = quote.rfind(" ", 0, limit)
        quote = quote[:cut if cut > limit // 2 else limit]
    return {**fact, "evidence": {**fact["evidence"], "quote": quote}}


def extract_document_facts(svc, req: dict, session: str | None) -> dict:
    session = require_session(session)
    doc = svc.private.document(session, req["document_id"])
    if doc is None:
        raise ToolError("not_found", f"Unknown document '{req['document_id']}'.")
    if doc["status"] == "pending":
        raise ToolError("extraction_pending", "The document is still being processed. Try again shortly.")
    if doc["status"] == "unsupported":
        raise ToolError("unsupported_document", doc["error"] or "Unsupported document.")
    if doc["status"] != "ready":
        raise ToolError("extraction_failed", "The document could not be processed.")
    wanted = set(req.get("fact_types") or [])
    order = {"recommendation": 0, "open_task": 1, "support_need": 2, "identity": 3, "appointment": 4, "vaccination_entry": 5}
    facts = sorted((_compact(f) for f in doc["facts"] if not wanted or f["type"] in wanted), key=lambda f: order[f["type"]])
    out = {"document_id": doc["document_id"], "document_type": doc["document_type"], "facts": facts,
           "medical_content_excluded": True, "truncated": False}
    for k in ("issued_at", "issuer"):
        if doc.get(k):
            out[k] = doc[k]
    while out["facts"] and encoded_size(out) > svc.settings.tool_output_budget:
        out["facts"] = out["facts"][:-1]
        out["truncated"] = True
    return out


def upload_document(svc, session: str, filename: str, mime: str, data: bytes, person_id: str | None = None) -> dict:
    """Store and process an uploaded document (HTTP API, not a model tool)."""
    session = require_session(session)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ToolError("invalid_arguments", "The file is larger than 15 MB.")
    if person_id and not svc.private.person_exists(session, person_id):
        raise ToolError("not_found", f"Unknown person '{person_id}'.")
    if mime not in doc_extract.SUPPORTED:
        raise ToolError("unsupported_document", "Only PDF, JPEG and PNG are supported.")
    document_id = svc.private.add_document(session, filename[:200], mime, data, person_id)
    try:
        result = doc_extract.process(document_id, data, mime, svc.medical_filter, svc.llm)
        svc.private.finish_document(document_id, result)
    except doc_extract.UnsupportedDocument as e:
        svc.private.finish_document(document_id, None, str(e), status="unsupported")
    except Exception:  # noqa: BLE001
        log.exception("document processing failed")
        svc.private.finish_document(document_id, None, "processing failed")
    doc = svc.private.document(session, document_id)
    return {**_doc_entry(doc), "facts": len(doc["facts"])}
