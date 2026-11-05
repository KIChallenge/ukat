"""Command line: `sv-knowledge build | index | stats | probe`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_settings


def _cmd_build(args, settings) -> int:
    from .build import build

    data_dir = Path(args.data) if args.data else settings.data_dir
    print(json.dumps(build(data_dir, settings.db_path, settings.var_dir, settings.catalog_dir), indent=2, ensure_ascii=False))
    return 0


def _cmd_index(args, settings) -> int:
    from .qdrant_index import index

    tiers = tuple(t.strip() for t in args.dense_tiers.split(",") if t.strip())
    print(json.dumps(index(settings, dense=args.dense, dense_tiers=tiers), indent=2))
    return 0


def _cmd_stats(args, settings) -> int:
    from . import db

    conn = db.connect(settings.db_path)
    out = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
    out["laws_by_tier"] = {r[0]: r[1] for r in conn.execute("SELECT tier, COUNT(*) FROM laws GROUP BY tier")}
    out["units_by_source"] = {r[0]: r[1] for r in conn.execute("SELECT source_type, COUNT(*) FROM units GROUP BY source_type")}
    out["medications_by_box"] = {r[0]: r[1] for r in conn.execute("SELECT box, COUNT(*) FROM medications GROUP BY box")}
    state = settings.var_dir / "index-state.json"
    if state.exists():
        out["index"] = json.loads(state.read_text())
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def _cmd_probe(args, settings) -> int:
    """Development check of raw retrieval (not the search_knowledge contract)."""
    from qdrant_client import QdrantClient, models

    from . import db
    from .embed import EmbeddingCache, VoyageEmbedder
    from .config import qdrant_client
    from .qdrant_index import DENSE, SPARSE
    from .sparse import Analyzer, query_vector

    conn = db.connect(settings.db_path)
    analyzer = Analyzer(r[0] for r in conn.execute("SELECT word FROM sparse_vocabulary"))
    ids, weights = query_vector(analyzer.terms(args.query))
    must = []
    if args.tiers:
        must.append(models.FieldCondition(key="tier", match=models.MatchAny(any=args.tiers.split(","))))
    flt = models.Filter(must=must) if must else None
    prefetch = [models.Prefetch(query=models.SparseVector(indices=ids, values=weights), using=SPARSE, limit=40, filter=flt)]
    if settings.voyage_api_key and not args.keyword_only:
        emb = VoyageEmbedder(settings.voyage_api_key, settings.voyage_model, settings.voyage_dimension,
                             settings.voyage_base_url, EmbeddingCache(settings.embeddings_cache_path))
        prefetch.append(models.Prefetch(query=emb.embed([args.query], "query")[0], using=DENSE, limit=40, filter=flt))
    client = qdrant_client(settings)
    res = client.query_points(settings.collection_alias, prefetch=prefetch,
                              query=models.FusionQuery(fusion=models.Fusion.RRF), limit=args.limit, with_payload=True)
    print(f"query terms: {analyzer.terms(args.query)}  channels: {len(prefetch)}")
    for p in res.points:
        u = conn.execute("SELECT citation, heading, tier, text FROM units WHERE unit_key=?", (p.payload["unit_key"],)).fetchone()
        snippet = u["text"][p.payload["start"]:p.payload["end"]].replace("\n", " ")[:140]
        print(f"{p.score:.4f}  [{p.payload['source_type']}/{u['tier'] or '-'}] {u['citation']} – {u['heading'][:50]}\n         {snippet}")
    return 0


def _cmd_call(args, settings) -> int:
    from .tools import KnowledgeService

    result = KnowledgeService(settings).call(args.tool, json.loads(args.args))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if "error" in result else 0


def _cmd_eval(args, settings) -> int:
    from .config import PACKAGE_ROOT
    from .evaluation import evaluate, export_backend, load_cases
    from .tools import KnowledgeService

    path = Path(args.file) if args.file else PACKAGE_ROOT / "eval" / "scenarios.yaml"
    cases = load_cases(path)
    if args.export_backend:
        n = export_backend(cases, Path(args.export_backend))
        print(f"wrote {n} search cases to {args.export_backend}")
        return 0
    report = evaluate(KnowledgeService(settings), cases, limit=args.limit, only=args.only)
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for r in report["cases"]:
        mark = {True: "PASS", False: "FAIL", None: "SKIP"}[r["passed"]]
        detail = ""
        if r["type"] == "search":
            detail = " ".join(f"#{x['rank']}" if x["rank"] else "miss" for x in r.get("ranks", [])) or "-"
            if not r["passed"]:
                detail += f"  forbidden={r.get('forbidden_hits')}" if r.get("forbidden_hits") else f"  got={r.get('results', [])[:4]}"
        elif r["type"] == "benefits" and not r["passed"]:
            detail = f"missing={r['missing']} forbidden={r['forbidden_hits']}"
        elif r["type"] == "document":
            detail = str(r.get("fact_counts", r.get("skipped", ""))) + ("" if r["passed"] else f"  {r['problems']}")
        print(f"{mark}  {r['type']:9} {r['id']:34} {detail}")
    print(json.dumps({k: report[k] for k in ("overall", "by_type", "by_scenario", "search")}, indent=2, ensure_ascii=False))
    rate = report["overall"]["pass_rate"] or 0.0
    return 0 if rate >= args.min_pass else 1


def _cmd_serve(args, settings) -> int:
    import uvicorn

    from .api import create_app
    from .tools import KnowledgeService

    uvicorn.run(create_app(KnowledgeService(settings)), host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sv-knowledge", description="SV-Lotse knowledge base")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="parse data into the SQLite knowledge DB")
    b.add_argument("--data", help="directory with the extracted data folders (default: SV_DATA_DIR)")
    i = sub.add_parser("index", help="index chunks into Qdrant")
    i.add_argument("--dense", choices=["auto", "on", "off"], default="auto")
    i.add_argument("--dense-tiers", default="core,context", help="law tiers that get dense embeddings")
    sub.add_parser("stats", help="show build and index statistics")
    p = sub.add_parser("probe", help="development retrieval check")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--tiers", help="comma-separated law tiers to restrict to")
    p.add_argument("--keyword-only", action="store_true")
    c = sub.add_parser("call", help="call a tool with JSON arguments")
    c.add_argument("tool")
    c.add_argument("args", nargs="?", default="{}")
    e = sub.add_parser("eval", help="run the evaluation scenarios (knowledge/eval/scenarios.yaml)")
    e.add_argument("--file", help="scenario file")
    e.add_argument("--limit", type=int, default=6, help="top-k for search cases")
    e.add_argument("--only", choices=["search", "benefits", "document"])
    e.add_argument("--min-pass", type=float, default=0.0, help="exit 1 below this overall pass rate")
    e.add_argument("--json", help="write the full report to this file")
    e.add_argument("--export-backend", help="write plain search cases in backend/evaluate.py format and exit")
    sv = sub.add_parser("serve", help="serve the tools over HTTP (development)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8770)
    args = parser.parse_args(argv)
    settings = load_settings()
    handlers = {"build": _cmd_build, "index": _cmd_index, "stats": _cmd_stats, "probe": _cmd_probe,
                "call": _cmd_call, "serve": _cmd_serve, "eval": _cmd_eval}
    return handlers[args.cmd](args, settings)


if __name__ == "__main__":
    sys.exit(main())
