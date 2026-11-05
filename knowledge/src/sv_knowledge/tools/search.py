"""search_knowledge: hybrid retrieval with pre-ranking filters, client-side RRF,
one hit per native unit, contract text windows and byte budgets."""

from __future__ import annotations

import json
import logging

from qdrant_client import models

from ..qdrant_index import DENSE, SPARSE
from ..sparse import query_vector
from .core import ToolError, encoded_size, window
from .service import SOURCE_TYPES

log = logging.getLogger("sv_knowledge.search")

CANDIDATES = 50
RRF_K = 60
# Weighted RRF: the semantic channel handles colloquial questions far better;
# keywords still decide exact legal terms. Source priors favour the curated
# catalogue and plain-language guide over provider-facing fee schedules/EKO.
CHANNEL_WEIGHT = {"semantic": 1.0, "keyword": 0.6}


def channel_weight(channel: str, n_channels: int, has_dense: bool) -> float:
    """Weighted RRF, but a point that has no dense vector (e.g. specialist-tier law, sparse-only
    by design) can only ever be found by keywords – its keyword rank then counts fully."""
    if n_channels < 2 or (channel == "keyword" and not has_dense):
        return 1.0
    return CHANNEL_WEIGHT[channel]


SOURCE_WEIGHT = {"benefit": 1.5, "guide": 1.15, "law": 1.0, "form": 1.0, "fee_schedule": 0.8, "eko": 0.8}
PASSAGE_CHARS = (700, 450, 250, 120)  # normal projection, then budget fallbacks
SCOPE_TIERS = {"core": ["core"], "extended": ["core", "context"], "all": ["core", "context", "specialist"]}


def _filter(searchable: list[str], tiers: list[str], insurer: str | None, region: str | None) -> models.Filter:
    source_conditions: list = []
    if "law" in searchable:
        source_conditions.append(models.Filter(must=[
            models.FieldCondition(key="source_type", match=models.MatchValue(value="law")),
            models.FieldCondition(key="tier", match=models.MatchAny(any=tiers)),
        ]))
    others = [s for s in searchable if s != "law"]
    if others:
        source_conditions.append(models.FieldCondition(key="source_type", match=models.MatchAny(any=others)))
    must: list = [models.Filter(should=source_conditions)]
    if insurer:
        must.append(models.Filter(should=[
            models.FieldCondition(key="insurers", match=models.MatchAny(any=[insurer])),
            models.IsEmptyCondition(is_empty=models.PayloadField(key="insurers")),
        ]))
    if region:
        must.append(models.FieldCondition(key="region", match=models.MatchAny(any=[region, "at"])))
    return models.Filter(must=must)


def _read_ref(unit, offset: int) -> dict:
    st = unit["source_type"]
    if st == "law":
        return {"tool": "read_law_section",
                "args": {"law_id": unit["source_id"], "unit": unit["unit"], "number": unit["number"], "offset": offset}}
    if st in ("guide", "fee_schedule"):
        return {"tool": "read_source_page", "args": {"source_id": unit["source_id"], "page": int(unit["number"]), "offset": offset}}
    if st == "eko":
        return {"tool": "lookup_medication", "args": {"pharma_nr": unit["number"]}}
    if st == "benefit":
        return {"tool": "get_benefit", "args": {"benefit_id": unit["number"]}}
    return {"tool": "get_form", "args": {"form_id": unit["number"]}}


def _passage(unit, start: int, end: int, chars: int, match: str) -> dict:
    text = unit["text"]
    w = window(text, start, min(end - start, chars) if end > start else chars)
    title = unit["title"] if not unit["heading"] or unit["source_type"] != "law" else f"{unit['title']} – {unit['heading']}"
    p = {
        "source_type": unit["source_type"],
        "title": title,
        "citation": unit["citation"],
        "region": unit["region"],
        "insurers": json.loads(unit["insurers"]),
        **w,
        "match": match,
        "read": _read_ref(unit, start),
    }
    if unit["source_type"] == "law":
        p["tier"] = unit["tier"]
        if unit["in_force_from"]:
            p["in_force_from"] = unit["in_force_from"]
    return p


def search_knowledge(svc, req: dict) -> dict:
    query = req["query"]
    requested = req.get("source_types") or list(SOURCE_TYPES)
    scope = req.get("scope", "core")
    limit = req.get("limit", 6)
    tiers = SCOPE_TIERS[scope]

    status: dict[str, dict] = {}
    searchable: list[str] = []
    for st in SOURCE_TYPES:
        if st not in requested:
            status[st] = {"state": "skipped", "mode": "none", "degraded": False}
        elif not svc.indexed.get(st):
            status[st] = {"state": "not_indexed", "mode": "none", "degraded": False}
        else:
            searchable.append(st)

    applied = {"source_types": [s for s in SOURCE_TYPES if s in requested], "scope": scope}
    for key in ("insurer", "region"):
        if req.get(key):
            applied[key] = req[key]
    base = {"version": 1, "limits": {"results": limit}, "applied_filters": applied}
    if not searchable:
        return {**base, "results": [], "source_status": status, "partial": False, "truncated": False}

    flt = _filter(searchable, tiers, req.get("insurer"), req.get("region"))
    rankings: dict[str, list] = {}
    sparse_ok = dense_ok = False
    dense_expected = svc.embedder is not None and svc.dense_available

    ids, weights = query_vector(svc.analyzer.terms(query, query=True))
    if ids:
        try:
            res = svc.client.query_points(svc.collection, query=models.SparseVector(indices=ids, values=weights),
                                          using=SPARSE, query_filter=flt, limit=CANDIDATES, with_payload=True)
            rankings["keyword"] = res.points
            sparse_ok = True
        except Exception:
            log.exception("sparse search failed")
    else:
        sparse_ok = True  # only stop words: keyword channel legitimately has nothing to match
        rankings["keyword"] = []
    if dense_expected:
        try:
            vector = svc.embedder.embed([query], "query")[0]
            res = svc.client.query_points(svc.collection, query=vector, using=DENSE, query_filter=flt,
                                          limit=CANDIDATES, with_payload=True)
            rankings["semantic"] = res.points
            dense_ok = True
        except Exception:
            log.exception("dense search failed")

    if not sparse_ok and not dense_ok:
        raise ToolError("search_unavailable", "Knowledge search is temporarily unavailable.")
    mode = "hybrid" if sparse_ok and dense_ok else ("keyword" if sparse_ok else "semantic")
    degraded = (dense_expected and not dense_ok) or not sparse_ok
    for st in searchable:
        status[st] = {"state": "searched", "mode": mode, "degraded": degraded}

    # client-side RRF; keep per point which channels found it
    scores: dict[str, float] = {}
    channels: dict[str, set] = {}
    payloads: dict[str, dict] = {}
    for channel, points in rankings.items():
        for rank, p in enumerate(points):
            pid = str(p.id)
            weight = channel_weight(channel, len(rankings), p.payload.get("has_dense", True))
            scores[pid] = scores.get(pid, 0.0) + weight * SOURCE_WEIGHT[p.payload["source_type"]] / (RRF_K + rank + 1)
            channels.setdefault(pid, set()).add(channel)
            payloads[pid] = p.payload

    # one hit per native unit (best-scoring chunk wins)
    best: dict[str, str] = {}
    for pid in sorted(scores, key=scores.get, reverse=True):
        best.setdefault(payloads[pid]["unit_key"], pid)
    selected = sorted(best.items(), key=lambda kv: scores[kv[1]], reverse=True)[:limit]

    hits = []
    for unit_key, pid in selected:
        unit = svc.unit(unit_key)
        if unit is None:  # index and DB out of sync for this unit: never return unverifiable text
            continue
        ch = channels[pid]
        match = "hybrid" if len(ch) == 2 else ("keyword" if "keyword" in ch else "semantic")
        start, end = payloads[pid]["start"], payloads[pid]["end"]
        if unit["source_type"] == "benefit":  # always open a catalogue entry with its summary
            start, end = 0, len(unit["text"])
        hits.append((unit, start, end, match))

    partial = any(s["state"] == "unavailable" or s["degraded"] for s in status.values())
    truncated = False
    for level, chars in enumerate(PASSAGE_CHARS):
        results = [_passage(u, s, e, chars, m) for u, s, e, m in hits]
        out = {**base, "results": results, "source_status": status, "partial": partial, "truncated": truncated}
        if encoded_size(out) <= svc.settings.tool_output_budget:
            return out
        truncated = True
    while results:
        results.pop()
        out = {**base, "results": results, "source_status": status, "partial": partial, "truncated": True}
        if encoded_size(out) <= svc.settings.tool_output_budget:
            return out
    raise ToolError("result_budget_exceeded", "Not even one result fits the output budget; request fewer results.")
