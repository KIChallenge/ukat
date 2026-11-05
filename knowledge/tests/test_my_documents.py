"""A user's own documents: kept per account, searchable, never visible to others."""
import datetime as dt

import pytest
from conftest import FakeEmbedder
from test_documents import ELGA, letter_pdf, make_pdf

from sv_knowledge.private_store import user_scope


@pytest.fixture()
def mine(service_factory):
    svc = service_factory(embedder=FakeEmbedder())
    yield svc
    for owner in ("anna", "bert"):
        svc.private.delete_session(user_scope(owner))
    for session in ("chat-session-0000001", "chat-session-0000002"):
        svc.private.delete_session(session)


def test_upload_list_and_isolation(mine):
    up = mine.upload_user_document("anna", "brief.pdf", "application/pdf", letter_pdf())
    assert up["extraction_status"] == "ready" and up["type_label"] == "Entlassungsbrief"
    assert up["indexed"] is True and up["facts"] >= 1
    assert [d["document_id"] for d in mine.user_documents("anna")["documents"]] == [up["document_id"]]
    assert mine.user_documents("bert")["documents"] == []
    assert mine.user_documents("")["error"]["code"] == "invalid_arguments"
    # Another user's chat context never contains the document, even by id.
    assert mine.user_document_context("bert", [up["document_id"]], "Rehabilitation")["dokumente"] == []


def test_context_has_attached_facts_without_identity(mine):
    up = mine.upload_user_document("anna", "brief.pdf", "application/pdf", letter_pdf())
    ctx = mine.user_document_context("anna", [up["document_id"]], "")
    (doc,) = ctx["dokumente"]
    assert doc["angehaengt"] is True and doc["art"] == "Entlassungsbrief"
    types = {f["typ"] for f in doc["hinweise"]}
    assert "identity" not in types and "recommendation" in types
    assert all("zitat" not in f and f["hinweis"] for f in doc["hinweise"])
    assert ctx["uebersicht"][0]["id"] == up["document_id"]


def test_search_finds_related_documents_of_the_same_user_only(mine):
    reha = mine.upload_user_document("anna", "brief.pdf", "application/pdf", letter_pdf())
    other = mine.upload_user_document("anna", "befund.pdf", "application/pdf", make_pdf(ELGA))
    mine.upload_user_document("bert", "fremd.pdf", "application/pdf", letter_pdf())
    ctx = mine.user_document_context("anna", [other["document_id"]], "Rehabilitation Antrag")
    ids = [d["id"] for d in ctx["dokumente"]]
    assert ids[0] == other["document_id"] and reha["document_id"] in ids
    assert all(d["id"] in {reha["document_id"], other["document_id"]} for d in ctx["dokumente"])


def test_keyword_fallback_without_embedder(service_factory):
    svc = service_factory()
    try:
        up = svc.upload_user_document("anna", "brief.pdf", "application/pdf", letter_pdf())
        assert up["indexed"] is False
        ctx = svc.user_document_context("anna", [], "Rehabilitation")
        assert [d["id"] for d in ctx["dokumente"]] == [up["document_id"]]
        assert ctx["dokumente"][0]["angehaengt"] is False
    finally:
        svc.private.delete_session(user_scope("anna"))


def test_linked_session_sees_user_documents_and_they_do_not_expire(mine):
    up = mine.upload_user_document("anna", "brief.pdf", "application/pdf", letter_pdf())
    session = "chat-session-0000001"
    assert mine.call("list_documents", {}, session=session)["documents"] == []
    mine.link_session_user(session, "anna")
    assert [d["document_id"] for d in mine.call("list_documents", {}, session=session)["documents"]] == [up["document_id"]]
    assert "facts" in mine.call("extract_document_facts", {"document_id": up["document_id"]}, session=session)
    # Deleting the chat session keeps the user's documents.
    mine.private.delete_session(session)
    assert len(mine.user_documents("anna")["documents"]) == 1
    # Session uploads expire, user documents stay.
    old = (dt.datetime.now(dt.UTC) - dt.timedelta(days=30)).isoformat()
    mine.upload_document("chat-session-0000002", "alt.pdf", "application/pdf", letter_pdf())
    mine.private.conn.execute("UPDATE documents SET updated_at=?", (old,))
    mine.private.conn.commit()
    assert len(mine.user_documents("anna")["documents"]) == 1
    assert mine.call("list_documents", {}, session="chat-session-0000002")["documents"] == []
