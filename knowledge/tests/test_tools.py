import json

from conftest import FakeEmbedder


def ok(svc, tool, args):
    result = svc.call(tool, args)
    assert "error" not in result, result
    assert svc.contract.response_errors(tool, result) == [], svc.contract.response_errors(tool, result)
    return result


def err(svc, tool, args):
    result = svc.call(tool, args)
    assert "error" in result, result
    assert svc.contract.response_errors(tool, result) == []
    return result["error"]


def windows_are_consistent(p):
    end = p["offset"] + len(p["content"])
    assert end <= p["total_chars"]
    assert p["next_offset"] == (end if end < p["total_chars"] else None)
    assert p["content_complete"] == (p["offset"] == 0 and end == p["total_chars"])


def test_hybrid_search_finds_law_and_benefit(service_factory):
    svc = service_factory(embedder=FakeEmbedder())
    r = ok(svc, "search_knowledge", {"query": "Pflegegeld Anspruchsvoraussetzungen sechs Monate"})
    citations = [p["citation"] for p in r["results"]]
    assert "§ 4 BPGG" in citations and "SV-Lotse Leistungskatalog: Pflegegeld" in citations
    assert r["source_status"]["law"] == {"state": "searched", "mode": "hybrid", "degraded": False}
    assert r["source_status"]["form"]["state"] == "searched" and r["partial"] is False
    assert len(citations) == len(set(citations))  # one hit per unit
    for p in r["results"]:
        windows_are_consistent(p)
    law = next(p for p in r["results"] if p["citation"] == "§ 4 BPGG")
    assert law["read"] == {"tool": "read_law_section", "args": {"law_id": "BPGG", "unit": "PARA", "number": "4", "offset": law["offset"]}}
    assert law["tier"] == "core" and law["title"] == "Bundespflegegeldgesetz – Anspruchsvoraussetzungen"


def test_scope_filters_specialist_tier(service_factory):
    svc = service_factory()
    core = ok(svc, "search_knowledge", {"query": "Pflegegeld Abkommen Vertragsstaat", "source_types": ["law"]})
    assert all(p["tier"] == "core" for p in core["results"])
    every = ok(svc, "search_knowledge", {"query": "Pflegegeld Abkommen Vertragsstaat", "source_types": ["law"], "scope": "all"})
    assert any(p["tier"] == "specialist" for p in every["results"])
    assert core["source_status"]["guide"]["state"] == "skipped"


def test_insurer_and_region_filters(service_factory):
    svc = service_factory()
    oegk = ok(svc, "search_knowledge", {"query": "Transportkosten gehunfähig", "insurer": "oegk"})
    assert "§ 103 GSVG" not in [p["citation"] for p in oegk["results"]]  # SVS-specific text excluded
    assert "§ 135 ASVG" in [p["citation"] for p in oegk["results"]]  # applies to every insurer
    svs = ok(svc, "search_knowledge", {"query": "Transportkosten gehunfähig", "insurer": "svs"})
    assert "§ 103 GSVG" in [p["citation"] for p in svs["results"]]
    assert all(p["region"] in ("at", "tirol") for p in
               ok(svc, "search_knowledge", {"query": "Pflegegeld Landesstelle", "region": "tirol", "scope": "all"})["results"])


def test_embedding_outage_degrades_to_keyword(service_factory):
    svc = service_factory(embedder=FakeEmbedder(fail=True))
    r = ok(svc, "search_knowledge", {"query": "Pflegegeld"})
    assert r["source_status"]["law"] == {"state": "searched", "mode": "keyword", "degraded": True}
    assert r["partial"] is True and r["results"]


def test_without_embedder_is_keyword_not_degraded(service_factory):
    r = ok(service_factory(), "search_knowledge", {"query": "Pflegegeld"})
    assert r["source_status"]["law"] == {"state": "searched", "mode": "keyword", "degraded": False} and not r["partial"]


def test_budget_shortens_then_reports(service_factory):
    small = service_factory(budget=2048)
    r = ok(small, "search_knowledge", {"query": "Pflegegeld Betreuungsbedarf Hilfsbedarf", "limit": 10})
    assert len(json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode()) <= 2048  # compact = wire format
    for p in r["results"]:
        windows_are_consistent(p)


def test_invalid_arguments_and_unknown_tool(service_factory):
    svc = service_factory()
    assert err(svc, "search_knowledge", {"query": "   "})["code"] == "invalid_arguments"
    assert err(svc, "search_knowledge", {"query": "x", "bucket": "a"})["code"] == "invalid_arguments"
    assert err(svc, "search_knowledge", {"query": "x", "region": None})["code"] == "invalid_arguments"
    assert err(svc, "nope", {})["code"] == "not_found"


def test_read_law_section_window_and_links(service_factory):
    svc = service_factory()
    r = ok(svc, "read_law_section", {"law_id": "BPGG", "number": "5", "limit": 500})
    windows_are_consistent(r)
    assert r["next_offset"] and not r["content_complete"]
    more = ok(svc, "read_law_section", {"law_id": "BPGG", "number": "5", "offset": r["next_offset"], "limit": 500})
    assert more["offset"] == r["next_offset"]
    full = ok(svc, "read_law_section", {"law_id": "BPGG", "number": "4"})
    assert full["content_complete"] and full["references"][0]["citation"] == "§ 22 BPGG"
    assert full["next"]["args"]["number"] == "5" and "previous" not in full
    assert err(svc, "read_law_section", {"law_id": "BPGG", "number": "999"})["code"] == "not_found"
    assert err(svc, "read_law_section", {"law_id": "NOPE", "number": "1"})["code"] == "not_found"


def test_read_source_page(service_factory):
    svc = service_factory()
    r = ok(svc, "read_source_page", {"source_id": "oegk_serviceratgeber_2026", "page": 25})
    assert r["printed_pages"] == "48–49" and r["content_complete"]
    assert err(svc, "read_source_page", {"source_id": "oegk_serviceratgeber_2026", "page": 26})["code"] == "not_found"


def test_benefits(service_factory):
    svc = service_factory()
    cards = ok(svc, "list_benefits", {"life_situation": "pflegebedarf"})
    assert [c["benefit_id"] for c in cards["benefits"]] == ["pflegegeld"] and cards["benefits"][0]["has_form"]
    assert ok(svc, "list_benefits", {"life_situation": "kind_familie"})["total"] == 0
    summary = ok(svc, "get_benefit", {"benefit_id": "pflegegeld"})
    assert "amounts" not in summary and summary["unknowns"] == ["Beträge 2026 unbekannt."]
    assert summary["key_conditions"][0]["basis"]["read"]["tool"] == "read_law_section"
    details = ok(svc, "get_benefit", {"benefit_id": "pflegegeld", "view": "details"})
    assert details["amounts"][0]["basis"]["citation"] == "ÖGK Serviceratgeber 2026, S. 48–49"
    assert err(svc, "get_benefit", {"benefit_id": "pflegegelt"})["code"] == "not_found"


def test_lookup_medication(service_factory):
    svc = service_factory()
    r = ok(svc, "lookup_medication", {"query": "mutaflor"})
    item = r["items"][0]
    assert (item["box"], item["approval"], item["kvp_eur"]) == ("yellow", "prior_approval", 10.0)
    assert "Nur bei Colitis." in item["restrictions"][0]["text"]
    ind = ok(svc, "lookup_medication", {"pharma_nr": "0003582"})["items"][0]
    assert ind["approval"] == "none_required" and ind["restrictions"][0] == {"code": "IND", "text": "Wenn eine kleinere Packung nicht reicht"}
    akineton = ok(svc, "lookup_medication", {"query": "Akineton"})["items"][0]
    assert akineton["restrictions"][0]["code"] == "N" and "Allgemeinmedizin" in akineton["restrictions"][0]["text"]
    assert ok(svc, "lookup_medication", {"query": "gibtsnicht"})["total_matches"] == 0


def test_list_sources(service_factory):
    svc = service_factory()
    core = ok(svc, "list_sources", {"source_type": "law", "tier": "core"})
    assert {s["source_id"] for s in core["sources"]} == {"BPGG", "GSVG", "ASVG"}
    everything = ok(svc, "list_sources", {})
    types = {s["source_type"] for s in everything["sources"]}
    assert {"law", "guide", "eko", "benefit", "form"} <= types


def test_openai_tool_definitions_are_self_contained(service_factory):
    defs = service_factory().openai_tools()
    assert {d["function"]["name"] for d in defs} >= {"search_knowledge", "get_benefit", "list_sources"}
    assert "$ref" not in json.dumps(defs)


def test_channel_weight_does_not_penalise_sparse_only_points():
    from sv_knowledge.tools.search import CHANNEL_WEIGHT, channel_weight

    assert channel_weight("keyword", 2, has_dense=False) == 1.0  # specialist law: keywords are its only channel
    assert channel_weight("keyword", 2, has_dense=True) == CHANNEL_WEIGHT["keyword"]
    assert channel_weight("semantic", 2, has_dense=True) == CHANNEL_WEIGHT["semantic"]
    assert channel_weight("keyword", 1, has_dense=True) == 1.0  # single channel: unweighted
