"""Search over a user's own uploaded documents.

Page texts are chunked and embedded (Voyage, input_type document) into a
separate Qdrant collection. Every point carries its owner and every search
filters on it, so one account never finds another account's documents. The
collection name does not start with the public alias, so public index builds
never touch it.

Without an embedder, or if Qdrant/Voyage fail, search falls back to a simple
keyword overlap over the stored page texts. Search results are only document
and page references; callers decide what of a document a model may see.
"""

from __future__ import annotations

import logging
import re
import uuid

log = logging.getLogger("sv_knowledge.user_documents")

COLLECTION = "sv_user_documents"
CHUNK_CHARS = 1200
OVERLAP = 200
_WORD = re.compile(r"\w{4,}", re.UNICODE)


def chunks(pages: list[str], size: int = CHUNK_CHARS, overlap: int = OVERLAP) -> list[tuple[int, str]]:
    """(page number, text) windows; short pages stay whole."""
    out = []
    for number, text in enumerate(pages, start=1):
        text = " ".join(text.split())
        start = 0
        while start < len(text):
            out.append((number, text[start:start + size]))
            if start + size >= len(text):
                break
            start += size - overlap
    return out


def _words(text: str) -> set[str]:
    return {w.casefold() for w in _WORD.findall(text)}


def keyword_search(query: str, documents: list[dict], limit: int) -> list[dict]:
    """documents: [{document_id, pages}] → best pages by shared words."""
    wanted = _words(query)
    if not wanted:
        return []
    scored = []
    for doc in documents:
        for number, page in enumerate(doc.get("pages") or [], start=1):
            overlap = len(wanted & _words(page))
            if overlap:
                scored.append({"document_id": doc["document_id"], "page": number, "score": overlap / len(wanted)})
    scored.sort(key=lambda hit: -hit["score"])
    return scored[:limit]


class UserDocumentIndex:
    def __init__(self, client, embedder, dimension: int, collection: str = COLLECTION):
        self.client, self.embedder, self.dimension, self.collection = client, embedder, dimension, collection

    @property
    def enabled(self) -> bool:
        return self.client is not None and self.embedder is not None

    def _ensure(self) -> None:
        from qdrant_client import models

        if not self.client.collection_exists(self.collection):
            self.client.create_collection(self.collection, vectors_config=models.VectorParams(
                size=self.dimension, distance=models.Distance.COSINE))

    def add(self, owner: str, document_id: str, pages: list[str]) -> bool:
        """Embed and store one document. False if indexing is unavailable (keyword search still works)."""
        parts = chunks(pages)
        if not self.enabled or not parts:
            return False
        try:
            from qdrant_client import models

            vectors = self.embedder.embed([text for _, text in parts], "document")
            self._ensure()
            self.client.upsert(self.collection, points=[
                models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}#{i}")), vector=vector,
                                   payload={"owner": owner, "document_id": document_id, "page": page})
                for i, ((page, _), vector) in enumerate(zip(parts, vectors, strict=True))])
            return True
        except Exception:  # noqa: BLE001 – the upload itself stays valid
            log.exception("user document indexing failed")
            return False

    def search(self, owner: str, query: str, limit: int = 5) -> list[dict] | None:
        """Best chunks of this owner's documents, or None if dense search is unavailable."""
        if not self.enabled or not query.strip():
            return None
        try:
            from qdrant_client import models

            if not self.client.collection_exists(self.collection):
                return []
            vector = self.embedder.embed([query], "query")[0]
            flt = models.Filter(must=[models.FieldCondition(key="owner", match=models.MatchValue(value=owner))])
            points = self.client.query_points(self.collection, query=vector, query_filter=flt, limit=limit,
                                              with_payload=True).points
            return [{"document_id": p.payload["document_id"], "page": p.payload["page"], "score": p.score}
                    for p in points if p.payload.get("owner") == owner]
        except Exception:  # noqa: BLE001
            log.exception("user document search failed")
            return None
