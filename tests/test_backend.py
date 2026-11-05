import hashlib

from pypdf import PdfWriter

from backend.ingest import import_pdf
from backend.knowledge import KnowledgeStore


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


def test_reimport_replaces_pages_without_duplicates(tmp_path):
    store = populated_store(tmp_path)
    store.replace_document(document_id="reha", title="Aktuell", filename="reha.pdf",
                           sha256="b" * 64, pages=[(4, "Rehabilitation aktualisiert.")])
    from backend.models import SearchRequest
    assert store.page_count() == 1
    hit = store.search(SearchRequest(query="Reha")).hits[0]
    assert hit.source.page == 4
    assert hit.source.sha256 == "b" * 64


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


def test_legacy_dashboard_search_preserves_real_pdf_references(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import create_app
    from tests.fixtures import FixtureExecutor
    store=populated_store(tmp_path)
    monkeypatch.setenv('SV_KNOWLEDGE_DB',str(store.path))
    with TestClient(create_app(FixtureExecutor(),telemetry_path=tmp_path/'queries.sqlite')) as client:
        response=client.post('/api/v1/leistungen/suche',json={'query':'Rehabilitation'})
        assert response.status_code==200
        hit=response.json()['hits'][0]
        assert hit['source']=={'document_id':'reha','filename':'reha.pdf','sha256':'a'*64,'page':1}
        assert 'PDF' in response.json()['notice']
        assert client.post('/api/v1/leistungen/suche',json={'query':'Reha','limit':1.0}).status_code==422
