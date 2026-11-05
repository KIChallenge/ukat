"""A signed-in user's own documents: upload, list, and context for the chat.

Documents are stored under the user's scope (see ``PrivateStore``) and kept
without expiry. The chat model only ever sees metadata and the extracted
administrative facts (recommendations, open tasks, support needs, dates);
identity values, raw quotes and page text stay out of the model context. Page text is
used for search only, always filtered to the same user.
"""

from __future__ import annotations

from ..private_store import user_scope
from . import personal
from .core import ToolError

MAX_ATTACHED = 5
MAX_RELATED = 2
QUOTE_CHARS = 200
FACT_LIMIT = 8
TYPE_LABELS = {"entlassungsbrief": "Entlassungsbrief", "arztbrief": "Arztbrief", "befund_bildgebung": "Bildgebungsbefund",
               "laborbefund": "Laborbefund", "impfpass": "Impfpass", "sonstiges": "Dokument"}


def require_owner(owner: str | None) -> str:
    if not isinstance(owner, str) or not 1 <= len(owner) <= 200 or owner.strip() != owner:
        raise ToolError("invalid_arguments", "A signed-in account is required.")
    return owner


def _chat_fact(fact: dict) -> dict | None:
    """Generated administrative summary only: the raw quote can name diagnoses or treatments."""
    if fact["type"] == "identity" or not fact.get("summary"):
        return None
    out = {"typ": fact["type"], "seite": fact["evidence"]["page"], "hinweis": fact["summary"][:QUOTE_CHARS]}
    for source, target in (("category", "kategorie"), ("status", "status"), ("area", "bereich"),
                           ("timing_text", "zeitpunkt"), ("responsible_text", "zustaendig"),
                           ("setting", "setting"), ("date", "datum")):
        if fact.get(source):
            out[target] = fact[source]
    return out


def entry(doc: dict) -> dict:
    out = personal._doc_entry(doc)
    out["type_label"] = TYPE_LABELS.get(out["document_type"], "Dokument")
    if "facts" in doc:
        out["facts"] = sum(1 for f in doc["facts"] if f["type"] != "identity")
    return out


def upload(svc, owner: str, filename: str, mime: str, data: bytes) -> dict:
    owner = require_owner(owner)
    scope = user_scope(owner)
    result = personal.upload_document(svc, scope, filename, mime, data)
    doc = svc.private.document(scope, result["document_id"])
    if doc and doc["status"] == "ready":
        result["indexed"] = svc.user_index.add(owner, doc["document_id"], doc["pages"])
    result["type_label"] = TYPE_LABELS.get(result["document_type"], "Dokument")
    if doc:
        result["facts"] = sum(1 for f in doc["facts"] if f["type"] != "identity")
    return result


def documents(svc, owner: str) -> dict:
    scope = user_scope(require_owner(owner))
    docs = [svc.private.document(scope, d["document_id"]) for d in svc.private.documents(scope)]
    return {"documents": [entry(d) for d in reversed(docs) if d]}


def _context_entry(doc: dict, attached: bool) -> dict:
    facts = [f for f in (_chat_fact(f) for f in doc["facts"]) if f][:FACT_LIMIT]
    out = {"id": doc["document_id"], "datei": doc["filename"], "art": TYPE_LABELS.get(doc["document_type"] or "", "Dokument"),
           "status": doc["status"], "angehaengt": attached, "hinweise": facts}
    for source, target in (("issued_at", "datum"), ("issuer", "aussteller")):
        if doc.get(source):
            out[target] = doc[source]
    return out


def search(svc, owner: str, query: str, limit: int = 5) -> list[dict]:
    from ..documents.user_index import keyword_search

    scope = user_scope(require_owner(owner))
    hits = svc.user_index.search(owner, query, limit)
    if hits is None:
        docs = [svc.private.document(scope, d["document_id"]) for d in svc.private.documents(scope)]
        hits = keyword_search(query, [d for d in docs if d and d["status"] == "ready"], limit)
    return hits


def context(svc, owner: str, attached: list[str], query: str) -> dict:
    """What the chat may know: all documents (short), attached ones and the best related ones with facts."""
    scope = user_scope(require_owner(owner))
    listing = svc.private.documents(scope)
    if not listing:
        return {"dokumente": [], "uebersicht": []}
    known = {d["document_id"] for d in listing}
    chosen = [i for i in dict.fromkeys(attached) if i in known][:MAX_ATTACHED]
    related = []
    if query:
        for hit in search(svc, owner, query, limit=20):
            if hit["document_id"] in known and hit["document_id"] not in chosen and hit["document_id"] not in related:
                related.append(hit["document_id"])
    related = related[:MAX_RELATED]
    detailed = []
    for document_id, is_attached in [*((i, True) for i in chosen), *((i, False) for i in related)]:
        doc = svc.private.document(scope, document_id)
        if doc:
            detailed.append(_context_entry(doc, is_attached))
    overview = [{"id": d["document_id"], "datei": d["filename"],
                 "art": TYPE_LABELS.get(d["document_type"] or "", "Dokument"),
                 **({"datum": d["issued_at"]} if d.get("issued_at") else {})} for d in reversed(listing)][:20]
    return {"dokumente": detailed, "uebersicht": overview}
