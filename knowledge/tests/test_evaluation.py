from pathlib import Path

import yaml

from sv_knowledge.config import PACKAGE_ROOT
from sv_knowledge.evaluation import _matches, evaluate, export_backend, load_cases


def test_scenario_file_is_valid():
    cases = load_cases(PACKAGE_ROOT / "eval" / "scenarios.yaml")
    assert len(cases) >= 50 and {c["type"] for c in cases} == {"search", "benefits", "document"}


def test_expectation_matching():
    p = {"citation": "§ 4 BPGG", "content": "Der Pflegebedarf dauert voraussichtlich mindestens  sechs Monate."}
    assert _matches("§ 4 BPGG", p) and not _matches("§ 5 BPGG", p)
    assert _matches({"any_of": ["§ 5 BPGG", "§ 4 BPGG"]}, p)
    assert _matches({"citation": "§ 4 BPGG", "quote": "mindestens sechs Monate"}, p)  # whitespace-normalised
    assert not _matches({"citation": "§ 4 BPGG", "quote": "zwölf Monate"}, p)


def test_export_keeps_only_plain_search_cases(tmp_path: Path):
    cases = [
        {"id": "a", "type": "search", "query": "q1", "expect": ["§ 4 BPGG", {"citation": "§ 5 BPGG", "quote": "Stufe"}]},
        {"id": "b", "type": "search", "query": "q2", "region": "wien", "expect": ["x"]},          # filter
        {"id": "c", "type": "search", "query": "q3", "expect": [{"any_of": ["x", "y"]}]},          # alternatives
        {"id": "d", "type": "benefits", "life_situation": "kind_familie", "expect": ["x"]},
    ]
    assert export_backend(cases, tmp_path / "out.yaml") == 1
    out = yaml.safe_load((tmp_path / "out.yaml").read_text(encoding="utf-8"))
    assert out == [{"id": "a", "frage": "q1", "expected_citations": [{"citation": "§ 4 BPGG"},
                                                                      {"citation": "§ 5 BPGG", "quote": "Stufe"}]}]


def test_evaluate_on_synthetic_knowledge_base(service_factory):
    svc = service_factory()
    cases = [
        {"id": "hit", "type": "search", "scenario": "pflege", "query": "Pflegegeld sechs Monate", "expect": ["§ 4 BPGG"]},
        {"id": "miss", "type": "search", "scenario": "pflege", "query": "Pflegegeld", "expect": ["§ 999 BPGG"]},
        {"id": "filter", "type": "search", "scenario": "filter", "query": "Transportkosten", "insurer": "oegk",
         "expect": [], "forbid_contains": ["GSVG"]},
        {"id": "bundle", "type": "benefits", "scenario": "pflege", "life_situation": "pflegebedarf", "expect": ["pflegegeld"]},
        {"id": "doc", "type": "document", "scenario": "x", "file": "does/not/exist.pdf", "expect": {}},
    ]
    report = evaluate(svc, cases)
    by_id = {r["id"]: r for r in report["cases"]}
    assert by_id["hit"]["passed"] and by_id["hit"]["ranks"][0]["rank"] >= 1
    assert not by_id["miss"]["passed"] and by_id["filter"]["passed"] and by_id["bundle"]["passed"]
    assert by_id["doc"]["passed"] is None and report["overall"] == {"cases": 5, "passed": 3, "skipped": 1, "pass_rate": 0.75}
