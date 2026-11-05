"""A small synthetic knowledge base (SQLite + embedded Qdrant) for tool tests."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from sv_knowledge import catalog, db
from sv_knowledge.build import _insert_units
from sv_knowledge.chunking import chunk_unit
from sv_knowledge.config import PACKAGE_ROOT, load_settings
from sv_knowledge.model import Unit
from sv_knowledge.qdrant_index import index
from sv_knowledge.sparse import build_vocabulary


class FakeEmbedder:
    """Deterministic bag-of-words vectors: shared words → similar vectors."""

    profile = "fake@16"

    def __init__(self, fail: bool = False):
        self.fail = fail

    def embed(self, texts, input_type, progress=None):
        if self.fail:
            raise RuntimeError("embedding service down")
        out = []
        for t in texts:
            v = [0.0] * 16
            for w in t.lower().split():
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 16] += 1.0
            out.append(v if any(v) else [1.0] + [0.0] * 15)
        return out


def _law(law_id, number, heading, text, tier="core", insurers=(), title=None, region="at", abbr=None):
    blocks, pos = [], 0
    lines = [heading, *text.split("\n")]
    full = "\n".join(lines)
    for ln in lines:
        blocks.append((pos, pos + len(ln)))
        pos += len(ln) + 1
    abbr = abbr or law_id
    return Unit(unit_key=f"law:{law_id}:PARA:{number}", source_type="law", source_id=law_id, unit="PARA", number=number,
                citation=f"§ {number} {abbr}", title=title or f"{abbr}-Gesetz", heading=heading, text=full, blocks=blocks,
                in_force_from="2025-01-01", published_in="BGBl. I Nr. 1/2025", tier=tier, region=region,
                insurers=list(insurers), sort_key=f"PARA:{int(number):06d}")


LONG = " ".join(["Das Pflegegeld gebührt bei ständigem Betreuungsbedarf und Hilfsbedarf."] * 40)

UNITS = [
    _law("BPGG", "4", "Anspruchsvoraussetzungen", "§ 4. (1) Das Pflegegeld gebührt, wenn der Pflegebedarf voraussichtlich mindestens sechs Monate andauern wird.\n(2) Stufe 1: mehr als 65 Stunden monatlich.", title="Bundespflegegeldgesetz"),
    _law("BPGG", "5", "Höhe des Pflegegeldes", LONG, title="Bundespflegegeldgesetz"),
    _law("BPGG", "22", "Entscheidungsträger", "§ 22. Zuständig ist die Pensionsversicherungsanstalt für Pflegegeld.", title="Bundespflegegeldgesetz"),
    _law("GSVG", "103", "Transportkosten", "§ 103. Transportkosten für gehunfähige Versicherte der SVS.", insurers=["svs"]),
    _law("ASVG", "135", "Transportkosten", "§ 135. Transportkosten bei Gehunfähigkeit zur Krankenanstalt."),
    _law("AbkSozSi_Test", "1", "Pflegegeld im Abkommen", "Art. 1 Pflegegeld nach dem Abkommen mit dem Vertragsstaat.", tier="specialist"),
    _law("GO-LSA_OEGK_W", "3", "Landesstelle", "§ 3. Pflegegeld Ausschuss Landesstelle Wien.", tier="specialist", region="wien"),
]
PAGE = Unit(unit_key="page:oegk_serviceratgeber_2026:25", source_type="guide", source_id="oegk_serviceratgeber_2026",
            unit="PAGE", number="25", citation="ÖGK Serviceratgeber 2026, S. 48–49", title="Die ÖGK im Überblick",
            text="Medizinische Rehabilitation\nDie Zuzahlung für Rehabilitation beträgt 11,06 Euro täglich.",
            blocks=[(0, 27), (28, 87)], in_force_from="2026-01-01", insurers=["oegk"], sort_key="PAGE:00025",
            extra={"printed_pages": "48–49", "page_count": 59, "as_of": "2026-01-01"})


def _med(pharma, name, box, codes, rule=None, ind=None, kvp=1000):
    return (pharma, "100001", name, name.lower(), box, json.dumps(codes), "20 St", kvp, None, None, rule, ind, "raw")


def make_form_pdf(path: Path) -> Path:
    """Small AcroForm: three text fields (one short, for overflow) and one checkbox."""
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    for kind, name, rect, maxlen in [
        (pymupdf.PDF_WIDGET_TYPE_TEXT, "Fam.Name", (50, 50, 250, 70), 30),
        (pymupdf.PDF_WIDGET_TYPE_TEXT, "Leiden", (50, 80, 250, 100), 20),
        (pymupdf.PDF_WIDGET_TYPE_TEXT, "Leiden2", (50, 110, 250, 130), 20),
        (pymupdf.PDF_WIDGET_TYPE_TEXT, "Arzt", (50, 140, 250, 160), 40),
        (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "Pflegeberatung", (50, 170, 62, 182), 0),
    ]:
        w = pymupdf.Widget()
        w.field_type, w.field_name, w.rect = kind, name, pymupdf.Rect(*rect)
        if maxlen:
            w.text_maxlen = maxlen
        page.add_widget(w)
    doc.save(path)
    return path


FORM_DETAIL = {
    "purpose": "Testantrag auf Pflegegeld.", "benefit_ids": ["pflegegeld"],
    "submission": {"channels": ["post"], "address": "PVA, 1020 Wien"}, "attachments": ["Befunde in Kopie."],
    "sections": [
        {"id": "person", "title": "Persönliche Angaben", "fields": ["Fam.Name"]},
        {"id": "bedarf", "title": "Pflegebedarf", "fields": ["Leiden", "Leiden2", "Pflegeberatung"]},
        {"id": "arzt", "title": "Ärztlicher Teil", "filled_by": "physician", "fields": ["Arzt"]},
    ],
    "fields": {"Fam.Name": {"key": "person.family_name", "required": True},
               "Leiden": {"health": True, "required": True, "continues_in": "Leiden2"},
               "Leiden2": {"health": True}},
}


@pytest.fixture(scope="session")
def kb(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("kb")
    settings = replace(load_settings(), var_dir=root, db_path=root / "knowledge.sqlite",
                       embeddings_cache_path=root / "emb.sqlite", qdrant_path=root / "qdrant",
                       collection_alias="test_kb", voyage_api_key=None, voyage_dimension=16)
    conn = db.create(settings.db_path)
    laws = {u.source_id: u for u in UNITS}
    conn.executemany("INSERT INTO laws VALUES (?,?,?,?,?,?,?,?,?)", [
        (lid, lid, u.title, "BG", u.tier, "test", u.region, json.dumps(u.insurers), sum(x.source_id == lid for x in UNITS))
        for lid, u in laws.items()])
    conn.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)", ("oegk_serviceratgeber_2026", "guide",
                 "Die ÖGK im Überblick", "ÖGK Serviceratgeber 2026", "guide.pdf", 59, "2026-01-01", "at", '["oegk"]'))
    conn.executemany("INSERT INTO medications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        _med("0119273", "Mutaflor Kaps.", "yellow", ["RE1"], rule="Nur bei Colitis."),
        _med("0001318", "Akineton 2 mg Tabl.", "green", ["N"]),
        _med("0003582", "Aprednislon 5 mg Tabl.", "green", ["IND"], ind="Wenn eine kleinere Packung nicht reicht"),
    ])
    conn.execute("INSERT INTO refs VALUES (?,?,?,?,?,?)", ("law:BPGG:PARA:4", "BPGG", "PARA", "22", "§ 22", "law:BPGG:PARA:22"))
    from sv_knowledge.forms.registry import load_form

    pdf_path = make_form_pdf(root / "template.pdf")
    (root / "forms").mkdir()
    (root / "forms" / "pva_pflegegeld.pdf").write_bytes(pdf_path.read_bytes())
    forms = {"pva_pflegegeld": load_form({"form_id": "pva_pflegegeld", "title": "Antrag auf Pflegegeld (Test)",
                                          "file": "template.pdf", "authority": "pva"}, FORM_DETAIL, pdf_path)}
    benefit = catalog.resolve_benefit({
        "benefit_id": "pflegegeld", "name": "Pflegegeld", "category": "pflege_unterstuetzung",
        "life_situations": ["pflegebedarf"], "summary": "Geld bei Pflegebedarf von mindestens sechs Monaten.",
        "key_conditions": [{"text": "Pflegebedarf mindestens sechs Monate.", "basis": {"law": "BPGG", "number": "4"}}],
        "responsible": [{"authority": "pva", "applies_when": "Pension der PVA."}],
        "how_to_apply": ["Antrag stellen."], "forms": ["pva_pflegegeld"], "required_documents": [],
        "legal_basis": [{"law": "BPGG", "number": "4"}], "unknowns": ["Beträge 2026 unbekannt."], "as_of": "2026-01-01",
        "amounts": [{"label": "Zuzahlung", "value": "11,06 Euro", "as_of": "2026-01-01",
                     "basis": {"source": "oegk_serviceratgeber_2026", "page": 25}}],
    }, catalog.RefResolver({u.unit_key: (u.citation, u.source_type) for u in [*UNITS, PAGE]}, forms))
    conn.execute("INSERT INTO benefits VALUES (?,?,?)", ("pflegegeld", 0, db.dumps(benefit)))
    conn.executemany("INSERT INTO forms VALUES (?,?)", [(k, db.dumps(v)) for k, v in forms.items()])
    units = [*UNITS, PAGE, catalog.benefit_unit(benefit), catalog.form_unit(forms["pva_pflegegeld"], {"pflegegeld": "Pflegegeld"})]
    _insert_units(conn, units)
    chunks = [(c.chunk_id, c.unit_key, c.ordinal, c.start, c.end) for u in units for c in chunk_unit(u)]
    conn.executemany("INSERT INTO chunks VALUES (?,?,?,?,?)", chunks)
    conn.executemany("INSERT INTO sparse_vocabulary VALUES (?)", [(w,) for w in build_vocabulary(u.text for u in units)])
    conn.executemany("INSERT INTO meta VALUES (?,?)", [("build_id", "testbuild000001"), ("eko_as_of", "2026-09-23")])
    conn.commit()
    conn.close()
    index(settings, dense="on", embedder=FakeEmbedder(), log=lambda *_: None)
    return root


@pytest.fixture()
def service_factory(kb):
    from sv_knowledge.tools import KnowledgeService
    from sv_knowledge.config import qdrant_client

    created = []

    def make(embedder=None, budget=8192):
        settings = replace(load_settings(), var_dir=kb, db_path=kb / "knowledge.sqlite", qdrant_path=kb / "qdrant",
                           collection_alias="test_kb", voyage_api_key=None, voyage_dimension=16, tool_output_budget=budget,
                           private_db_path=kb / "private.sqlite")
        client = qdrant_client(settings)
        created.append(client)
        return KnowledgeService(settings, client=client, embedder=embedder)

    yield make
    for c in created:
        c.close()
