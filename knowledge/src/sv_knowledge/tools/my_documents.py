"""A signed-in user's own documents: upload, list, and context for the chat.

Documents are stored under the user's scope (see ``PrivateStore``) and kept
without expiry. For navigation the chat model only sees metadata and the extracted
administrative facts (recommendations, open tasks, support needs, dates). When the
person asks to have one of their own documents explained, ``text`` hands over its page
text with identity values (name, birth date, SV-Nummer, address, contact data)
blanked out. Search over page text is always filtered to the same user.
"""

from __future__ import annotations

import re

from ..private_store import user_scope
from . import personal
from .core import ToolError

MAX_ATTACHED = 5
MAX_RELATED = 2
QUOTE_CHARS = 200
FACT_LIMIT = 8
TEXT_CHARS = 24000  # page text handed to the explanation, per document
REDACTED = "[entfernt]"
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


# Identity data stays out of the explanation even where the extracted facts missed it.
_LABELLED = re.compile(r"(?im)^(name|patient(?:in)?|geburtsdatum|wohnadresse|adresse|anschrift|telefon|tel\.?|e-?mail)"
                       r"[ \t]*:?[ \t]*\n[ \t]*[^\n]+")
_INLINE = [
    # "geb. 01.01.1990", "geb. 4. März 1986", "geboren am 02.05.1940"
    re.compile(r"(?i)\b(?P<label>geb\.|geboren(?: am)?|geburtsdatum:?)\s*[^\n:]{0,25}?\b(19|20)\d{2}\b"),
    # SV-Nummer with or without label, also "1234 010190"
    re.compile(r"(?i)\b(?P<label>svnr|sv-?nr\.?|vsnr|sozialversicherungsnummer|versicherungsnummer)\s*:?\s*[\d /]{6,16}"),
    re.compile(r"(?<!\d)\d{4}[ /]?(0[1-9]|[12]\d|3[01])(0[1-9]|1[0-2])\d{2}(?!\d)"),
    re.compile(r"(?i)[\w.+-]+@[\w-]+\.[\w.-]+"),
    re.compile(r"(?<![\w])\+?\d[\d /-]{7,}\d(?![\w])"),
]


def _blank(match: re.Match) -> str:
    label = match.groupdict().get("label")
    return f"{label} {REDACTED}" if label else REDACTED


def redact(pages: list[str], facts: list[dict]) -> list[str]:
    """Page text without the identity values of the document (blanked, so the structure stays readable)."""
    values = []
    for fact in facts:
        if fact.get("type") != "identity" or not isinstance(fact.get("value"), str):
            continue
        if fact.get("key") in ("person.sex", "person.marital_status", "insurance.health_insurer"):
            continue  # not identifying on their own; the explanation may need them ("Patientin")
        values += fact["value"].split() if fact.get("key", "").startswith("person.") else [fact["value"]]
    words = sorted({v for v in values if len(v) >= 2}, key=len, reverse=True)
    out = []
    for text in pages:
        text = _LABELLED.sub(lambda m: m.group(0).split("\n")[0] + "\n" + REDACTED, text)
        for pattern in _INLINE:
            text = pattern.sub(_blank, text)
        for word in words:
            # Case-sensitive: the given name "Max" must not blank "max. 9 mm".
            text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", REDACTED, text)
        out.append(text)
    return out


def text(svc, owner: str, document_id: str) -> dict:
    """One own document for a plain-language explanation: metadata and redacted page text, never another user's."""
    scope = user_scope(require_owner(owner))
    doc = svc.private.document(scope, document_id) if isinstance(document_id, str) else None
    if not doc:
        raise ToolError("not_found", "Document not found.")
    out = {"id": doc["document_id"], "datei": doc["filename"],
           "art": TYPE_LABELS.get(doc["document_type"] or "", "Dokument"), "status": doc["status"], "seiten": []}
    if doc.get("issued_at"):
        out["datum"] = doc["issued_at"]
    if doc["status"] != "ready":
        return out
    budget = TEXT_CHARS
    for page in redact(doc.get("pages") or [], doc.get("facts") or []):
        page = re.sub(r"[ \t]+\n", "\n", page).strip()
        if budget <= 0:
            out["gekuerzt"] = True
            break
        if len(page) > budget:
            page, out["gekuerzt"] = page[:budget], True
        out["seiten"].append(page)
        budget -= len(page)
    return out
