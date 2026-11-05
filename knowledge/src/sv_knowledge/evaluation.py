"""`sv-knowledge eval`: scenario evaluation of retrieval, benefit routing and document extraction.

Runs directly against the library (no backend, no LLM answer generation). Search cases measure
whether the source that actually answers a question is among the top results; document cases
check the medical boundary on the real SV-Box findings.
"""

from __future__ import annotations

import time
from collections import defaultdict
from pathlib import Path

import yaml

from .documents import extract
from .documents.verify import norm

SEARCH_FILTERS = ("source_types", "scope", "insurer", "region")


def load_cases(path: Path) -> list[dict]:
    cases = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case ids")
    for c in cases:
        if c["type"] not in ("search", "benefits", "document"):
            raise ValueError(f"{c['id']}: unknown type {c['type']}")
    return cases


def _matches(expectation, passage: dict) -> bool:
    if isinstance(expectation, str):
        return passage["citation"] == expectation
    if "any_of" in expectation:
        return passage["citation"] in expectation["any_of"]
    if passage["citation"] != expectation["citation"]:
        return False
    quote = expectation.get("quote")
    return quote is None or norm(quote).casefold() in norm(passage["content"]).casefold()


def _label(expectation) -> str:
    if isinstance(expectation, str):
        return expectation
    if "any_of" in expectation:
        return " | ".join(expectation["any_of"])
    return expectation["citation"] + (f" [{expectation['quote']}]" if expectation.get("quote") else "")


def run_search(svc, case: dict, limit: int) -> dict:
    args = {"query": case["query"], "limit": case.get("limit", limit)}
    args.update({k: case[k] for k in SEARCH_FILTERS if k in case})
    started = time.time()
    result = svc.call("search_knowledge", args)
    ms = round((time.time() - started) * 1000)
    if "error" in result:
        return {"passed": False, "error": result["error"]["code"], "ms": ms}
    passages = result["results"]
    ranks = []
    for exp in case.get("expect", []):
        rank = next((i for i, p in enumerate(passages, start=1) if _matches(exp, p)), None)
        ranks.append({"expect": _label(exp), "rank": rank})
    forbidden = [p["citation"] for p in passages for s in case.get("forbid_contains", []) if s in p["citation"]]
    mode = result["source_status"].get("law", {}).get("mode")
    return {
        "passed": all(r["rank"] for r in ranks) and not forbidden,
        "ranks": ranks,
        "forbidden_hits": forbidden,
        "results": [p["citation"] for p in passages],
        "mode": mode,
        "partial": result["partial"],
        "ms": ms,
    }


def run_benefits(svc, case: dict) -> dict:
    args = {k: case[k] for k in ("category", "life_situation", "insurer", "region") if k in case}
    result = svc.call("list_benefits", args)
    listed = [b["benefit_id"] for b in result.get("benefits", [])]
    missing = [b for b in case.get("expect", []) if b not in listed]
    forbidden = [b for b in case.get("forbid", []) if b in listed]
    return {"passed": not missing and not forbidden, "listed": listed, "missing": missing, "forbidden_hits": forbidden}


def run_document(svc, case: dict) -> dict:
    path = svc.settings.data_dir / case["file"]
    if not path.exists():
        return {"passed": None, "skipped": "data not available"}
    result = extract.process("eval", path.read_bytes(), "application/pdf", svc.medical_filter, svc.llm)
    facts = result["facts"]
    found: dict[str, set] = defaultdict(set)
    for f in facts:
        found[f["type"]].add(f.get("category") or f.get("area") or f.get("key") or f.get("date"))
    problems = []
    for ftype, wanted in (case.get("expect") or {}).items():
        if isinstance(wanted, int):
            if len(found[ftype]) < wanted:
                problems.append(f"{ftype}: {len(found[ftype])} < {wanted}")
        else:
            missing = [w for w in wanted if w not in found[ftype]]
            if missing:
                problems.append(f"missing {ftype}: {missing}")
    for ftype in case.get("forbid_types", []):
        if found[ftype]:
            problems.append(f"forbidden {ftype}: {sorted(found[ftype])}")
    for f in facts:
        for term in case.get("forbid_quote", []):
            if term.casefold() in f["evidence"]["quote"].casefold():
                problems.append(f"fact {f['type']}/{f.get('category') or f.get('key')} quotes forbidden '{term}'")
        for field in ("summary", "timing_text", "responsible_text"):
            if f.get(field) and not svc.medical_filter.clean(f[field]):
                problems.append(f"{field} fails the medical filter: {f[field]!r}")
    counts = {t: sum(1 for f in facts if f["type"] == t) for t in sorted({f["type"] for f in facts})}
    return {"passed": not problems, "problems": problems, "fact_counts": counts, "extractor": result["extractor"]}


def evaluate(svc, cases: list[dict], limit: int = 6, only: str | None = None) -> dict:
    rows = []
    for case in cases:
        if only and case["type"] != only:
            continue
        if case["type"] == "search":
            outcome = run_search(svc, case, limit)
        elif case["type"] == "benefits":
            outcome = run_benefits(svc, case)
        else:
            outcome = run_document(svc, case)
        rows.append({"id": case["id"], "type": case["type"], "scenario": case.get("scenario", "-"), **outcome})

    def summary(selected):
        run = [r for r in selected if r["passed"] is not None]
        return {"cases": len(selected), "passed": sum(1 for r in run if r["passed"]),
                "skipped": len(selected) - len(run),
                "pass_rate": round(sum(1 for r in run if r["passed"]) / len(run), 3) if run else None}

    search_rows = [r for r in rows if r["type"] == "search" and r.get("ranks")]
    reciprocal = [1 / r["ranks"][0]["rank"] if r["ranks"][0]["rank"] else 0.0 for r in search_rows]
    by_type = {t: summary([r for r in rows if r["type"] == t]) for t in ("search", "benefits", "document")}
    by_scenario = {s: summary([r for r in rows if r["scenario"] == s]) for s in sorted({r["scenario"] for r in rows})}
    mode = next((r["mode"] for r in rows if r.get("mode")), None)
    return {
        "overall": summary(rows),
        "by_type": by_type,
        "by_scenario": by_scenario,
        "search": {"top_k": limit, "mrr_first_expectation": round(sum(reciprocal) / len(reciprocal), 3) if reciprocal else None,
                   "retrieval_mode": mode,
                   "median_ms": sorted(r["ms"] for r in rows if r["type"] == "search")[len(search_rows) // 2] if search_rows else None},
        "cases": rows,
        "note": "Retrieval and extraction check against expected sources; not a measure of generated answer quality.",
    }


def export_backend(cases: list[dict], path: Path) -> int:
    """Plain search cases in the format of backend/evaluate.py (no filters, no alternatives)."""
    out = []
    for c in cases:
        if c["type"] != "search" or not c.get("expect") or any(k in c for k in SEARCH_FILTERS):
            continue
        if any(isinstance(e, dict) and "any_of" in e for e in c["expect"]):
            continue
        expected = [{"citation": e} if isinstance(e, str) else {k: e[k] for k in ("citation", "quote") if k in e}
                    for e in c["expect"]]
        out.append({"id": c["id"], "frage": c["query"], "expected_citations": expected})
    header = ("# Generated by `sv-knowledge eval --export-backend` from knowledge/eval/scenarios.yaml.\n"
              "# Edit the scenarios file, not this export. Plain search cases only (no filters / alternatives).\n")
    path.write_text(header + yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
    return len(out)
