import hashlib

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.ingest import import_pdf
from backend.knowledge import KnowledgeStore
from backend.main import create_app


def populated_store(tmp_path):
    store = KnowledgeStore(tmp_path / "knowledge.sqlite")
    store.replace_document(
        document_id="reha",
        title="Reha-Antragsformular",
        filename="reha.pdf",
        sha256="a" * 64,
        pages=[(1, "Antrag auf Rehabilitation. Erforderliche Angaben und Unterlagen."),
               (2, "Unterschrift der antragstellenden Person.")],
    )
    return store


def test_search_returns_verifiable_source_and_does_not_invent_answers(tmp_path):
    store = populated_store(tmp_path)
    with TestClient(create_app(store)) as client:
        result = client.post("/api/v1/leistungen/suche", json={"query": "Reha", "limit": 3})
        assert result.status_code == 200
        hit = result.json()["hits"][0]
        assert "Rehabilitation" in hit["excerpt"]
        assert hit["source"] == {"document_id": "reha", "filename": "reha.pdf",
                                 "sha256": "a" * 64, "page": 1}
        assert client.post("/api/v1/leistungen/suche", json={"query": "Quantenphysik"}).json()["hits"] == []


def test_empty_corpus_is_visible_and_safe_query_tokens_do_not_break_sql(tmp_path):
    with TestClient(create_app(KnowledgeStore(tmp_path / "empty.sqlite"))) as client:
        assert client.get("/health").json()["indexed_pages"] == 0
        assert client.get("/health").json()["knowledge_ready"] is False
        assert client.post("/api/v1/leistungen/suche", json={"query": '" OR *; DROP TABLE x; --'}).status_code == 200


def test_invalid_inputs_are_rejected(tmp_path):
    with TestClient(create_app(populated_store(tmp_path))) as client:
        for body in [{"query": "  "}, {"query": "x" * 501}, {"query": "Reha", "limit": 0},
                     {"query": "Reha", "limit": 11}, {"query": "Reha", "unknown": "x"}]:
            assert client.post("/api/v1/leistungen/suche", json=body).status_code == 422


def test_mcp_initialization_tools_and_result_match_rest(tmp_path):
    with TestClient(create_app(populated_store(tmp_path))) as client:
        headers = {"Accept": "application/json, text/event-stream"}
        def rpc(method, params=None, request_id=1):
            return client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": request_id,
                               "method": method, "params": params or {}})
        init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "1"}})
        assert init.status_code == 200
        assert init.json()["result"]["serverInfo"]["name"] == "SV-Lotse"
        tools = rpc("tools/list").json()["result"]["tools"]
        assert [t["name"] for t in tools] == ["leistungen_suchen"]
        assert tools[0]["inputSchema"].get("additionalProperties") is False
        result = rpc("tools/call", {"name": "leistungen_suchen", "arguments": {"query": "Reha", "limit": 3}})
        assert not result.json()["result"].get("isError", False)
        rest = client.post("/api/v1/leistungen/suche", json={"query": "Reha", "limit": 3}).json()
        assert result.json()["result"]["structuredContent"] == rest
        invalid = rpc("tools/call", {"name": "leistungen_suchen", "arguments": {"query": "  "}})
        assert invalid.json()["result"]["isError"] is True
        extra = rpc("tools/call", {"name": "leistungen_suchen", "arguments": {"query": "Reha", "unknown": "x"}})
        assert extra.json()["result"]["isError"] is True


def test_reimport_replaces_pages_without_duplicates(tmp_path):
    store = populated_store(tmp_path)
    store.replace_document(document_id="reha", title="Aktuell", filename="reha.pdf",
                           sha256="b" * 64, pages=[(4, "Rehabilitation aktualisiert.")])
    with TestClient(create_app(store)) as client:
        assert client.get("/health").json()["indexed_pages"] == 1
        hit = client.post("/api/v1/leistungen/suche", json={"query": "Reha"}).json()["hits"][0]
        assert hit["source"]["page"] == 4
        assert hit["source"]["sha256"] == "b" * 64


def test_scanned_pdf_is_not_reported_as_indexed(tmp_path):
    pdf = tmp_path / "scan.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with pdf.open("wb") as f:
        writer.write(f)
    store = KnowledgeStore(tmp_path / "scan.sqlite")
    result = import_pdf(store, pdf, title="Scan")
    assert result["indexed_pages"] == 0
    assert result["empty_pages"] == [1]
    assert result["sha256"] == hashlib.sha256(pdf.read_bytes()).hexdigest()
