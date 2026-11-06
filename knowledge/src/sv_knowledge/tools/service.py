"""KnowledgeService: shared state for all public knowledge tools.

Usage (library):

    from sv_knowledge.tools import KnowledgeService
    svc = KnowledgeService.from_env()
    svc.call("search_knowledge", {"query": "Pflegegeld beantragen"})   # -> dict (result or {"error": ...})
    svc.openai_tools()                                                # function definitions for the LLM
"""

from __future__ import annotations

import json
import logging
import threading
from collections import Counter

from .. import db
from ..config import Settings, load_settings, qdrant_client
from ..embed import EmbeddingCache, VoyageEmbedder
from ..sparse import Analyzer
from .core import ToolError, load_contract

log = logging.getLogger("sv_knowledge.tools")

SOURCE_TYPES = ("benefit", "law", "guide", "fee_schedule", "eko", "form")


class KnowledgeService:
    def __init__(self, settings: Settings, *, client=None, embedder=None):
        self.settings = settings
        self.contract = load_contract(str(settings.contracts_dir / "sv-lotse-tools.schema.json"))
        self.conn = db.connect(settings.db_path)
        self.meta = {r["key"]: r["value"] for r in self.conn.execute("SELECT key, value FROM meta")}
        self.analyzer = Analyzer(r[0] for r in self.conn.execute("SELECT word FROM sparse_vocabulary"))
        self.client = client if client is not None else qdrant_client(settings)
        if embedder is None and settings.voyage_api_key:
            embedder = VoyageEmbedder(settings.voyage_api_key, settings.voyage_model, settings.voyage_dimension,
                                      settings.voyage_base_url, EmbeddingCache(settings.embeddings_cache_path), timeout=20)
        self.embedder = embedder
        self.lock = threading.Lock()  # sqlite connection + embedding cache are shared
        self.laws = {r["law_id"]: dict(r) for r in self.conn.execute("SELECT * FROM laws")}
        self.law_by_abbreviation = {v["abbreviation"].casefold(): k for k, v in self.laws.items()}
        self.sources = {r["source_id"]: dict(r) for r in self.conn.execute("SELECT * FROM sources")}
        self.benefits = [json.loads(r["data"]) for r in self.conn.execute("SELECT data FROM benefits ORDER BY ordinal")]
        self.benefit_by_id = {b["benefit_id"]: b for b in self.benefits}
        self.forms = {r["form_id"]: json.loads(r["data"]) for r in self.conn.execute("SELECT form_id, data FROM forms")}
        self.form_registry = self.forms  # full registry (sections, fields, policies) from the build
        from ..private_store import PrivateStore

        self.private = PrivateStore(settings.private_db_path or settings.var_dir / "private.sqlite")
        from ..documents.llm import AzureExtractor
        from ..documents.verify import MedicalFilter

        self.llm = AzureExtractor.from_env()
        from ..documents.user_index import UserDocumentIndex

        self.user_index = UserDocumentIndex(self.client, self.embedder, settings.voyage_dimension)
        substances = {r[0].split()[0] for r in self.conn.execute("SELECT name FROM atc WHERE length(code)=7") if r[0]}
        self.medical_filter = MedicalFilter(substances)
        self._medications = None
        self._index_info()

        from . import forms, handlers, personal, search  # noqa: PLC0415  (avoid import cycle)

        self.handlers = {
            "search_knowledge": search.search_knowledge,
            "read_law_section": handlers.read_law_section,
            "read_source_page": handlers.read_source_page,
            "list_sources": handlers.list_sources,
            "list_benefits": handlers.list_benefits,
            "get_benefit": handlers.get_benefit,
            "lookup_medication": handlers.lookup_medication,
            "list_forms": forms.list_forms,
            "get_form": forms.get_form,
        }
        # private tools additionally receive the caller's session (never chosen by the model)
        self.private_handlers = {
            "prefill_form": forms.prefill_form,
            "get_profile": personal.get_profile,
            "update_profile": personal.update_profile,
            "list_documents": personal.list_documents,
            "extract_document_facts": personal.extract_document_facts,
        }

    @classmethod
    def from_env(cls) -> KnowledgeService:
        return cls(load_settings())

    def _index_info(self) -> None:
        """Which sources are in the index, and whether dense vectors exist."""
        self.indexed: Counter[str] = Counter()
        self.dense_available = False
        self.index_build_id = None
        try:
            from qdrant_client import models

            alias = self.settings.collection_alias
            names = {a.alias_name: a.collection_name for a in self.client.get_aliases().aliases}
            if alias not in names:
                log.warning("Qdrant alias %s not found; every source reports not_indexed", alias)
                return
            self.collection = alias
            self.index_build_id = names[alias].rsplit("__", 1)[-1]
            for st in SOURCE_TYPES:
                flt = models.Filter(must=[models.FieldCondition(key="source_type", match=models.MatchValue(value=st))])
                self.indexed[st] = self.client.count(alias, count_filter=flt, exact=True).count
            dense_flt = models.Filter(must=[models.FieldCondition(key="has_dense", match=models.MatchValue(value=True))])
            self.dense_available = self.client.count(alias, count_filter=dense_flt, exact=True).count > 0
        except Exception:  # Qdrant down at startup: searches will report unavailable
            log.exception("could not read Qdrant index information")
        if self.index_build_id and not self.meta["build_id"].startswith(self.index_build_id):
            log.warning("Qdrant collection build %s differs from SQLite build %s; run `sv-knowledge index`",
                        self.index_build_id, self.meta["build_id"])

    @property
    def medications(self) -> list[dict]:
        if self._medications is None:
            self._medications = [dict(r) for r in self.conn.execute("SELECT * FROM medications")]
        return self._medications

    def unit(self, unit_key: str):
        return self.conn.execute("SELECT * FROM units WHERE unit_key=?", (unit_key,)).fetchone()

    # -- public API -------------------------------------------------------
    def tool_names(self) -> list[str]:
        return list(self.handlers) + list(self.private_handlers)

    def upload_document(self, session: str, filename: str, mime: str, data: bytes, person_id: str | None = None) -> dict:
        """Store + process an uploaded document for a session. Returns the list entry or {"error": …}."""
        from . import personal

        try:
            with self.lock:
                return personal.upload_document(self, session, filename, mime, data, person_id)
        except ToolError as e:
            return e.to_dict()

    # -- the signed-in user's own documents (HTTP API and chat context, not model tools) --
    def _mine(self, operation: str, *args):
        from . import my_documents

        try:
            with self.lock:
                return getattr(my_documents, operation)(self, *args)
        except ToolError as e:
            return e.to_dict()

    def upload_user_document(self, owner: str, filename: str, mime: str, data: bytes) -> dict:
        return self._mine("upload", owner, filename, mime, data)

    def user_documents(self, owner: str) -> dict:
        return self._mine("documents", owner)

    def user_document_context(self, owner: str, attached: list[str], query: str) -> dict:
        return self._mine("context", owner, attached, query)

    def user_document_text(self, owner: str, document_id: str) -> dict:
        return self._mine("text", owner, document_id)

    def link_session_user(self, session: str, owner: str) -> None:
        self.private.link_user(session, owner)

    def form_template(self, form_id: str):
        return self.settings.var_dir / "forms" / f"{form_id}.pdf"

    def openai_tools(self) -> list[dict]:
        return self.contract.openai_tools(self.tool_names())

    def call(self, name: str, args: object, session: str | None = None) -> dict:
        """Run a tool. `session` identifies the signed-in caller for private tools; it is set
        by the backend from its own authentication, never taken from model output."""
        try:
            if name not in self.handlers and name not in self.private_handlers:
                raise ToolError("not_found", f"Unknown tool '{name}'.")
            request = self.contract.validate_request(name, args)
            with self.lock:
                if name in self.private_handlers:
                    return self.private_handlers[name](self, request, session)
                return self.handlers[name](self, request)
        except ToolError as e:
            return e.to_dict()
        except Exception:
            log.exception("tool %s failed", name)
            return ToolError("internal_error", "Internal error.").to_dict()
