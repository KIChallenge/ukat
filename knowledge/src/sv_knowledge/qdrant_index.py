"""`sv-knowledge index`: SQLite chunks → Qdrant (dense Voyage + German BM25 sparse).

One collection per build and embedding profile; the alias (default
`sv_knowledge`) is switched only after a complete, successful upsert. The
previously active collection is kept for rollback, older ones are removed.
Points without a dense vector (no Voyage key, or a tier excluded from dense
embedding) remain searchable through the sparse channel.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models  # noqa: F401

from . import db
from .chunking import embedding_text
from .config import Settings, qdrant_client
from .embed import EmbeddingCache, VoyageEmbedder
from .model import Chunk, Unit
from .sparse import Analyzer, document_vector

DENSE = "dense"
SPARSE = "bm25"
PAYLOAD_INDEXES = {
    "source_type": models.PayloadSchemaType.KEYWORD,
    "source_id": models.PayloadSchemaType.KEYWORD,
    "tier": models.PayloadSchemaType.KEYWORD,
    "region": models.PayloadSchemaType.KEYWORD,
    "insurers": models.PayloadSchemaType.KEYWORD,
    "unit_key": models.PayloadSchemaType.KEYWORD,
}
DEFAULT_DENSE_TIERS = ("core", "context")  # non-law sources are always embedded


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"sv-knowledge:{chunk_id}"))


def collection_name(settings: Settings, build_id: str) -> str:
    slug = settings.embedding_profile.replace("@", "-").replace(".", "-")
    return f"{settings.collection_alias}__{slug}__{build_id[:10]}"


def _ensure_collection(client: QdrantClient, name: str, dimension: int) -> None:
    if client.collection_exists(name):
        return
    client.create_collection(
        name,
        vectors_config={DENSE: models.VectorParams(size=dimension, distance=models.Distance.COSINE)},
        sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    for field, schema in PAYLOAD_INDEXES.items():
        client.create_payload_index(name, field, field_schema=schema)


def _load(conn) -> tuple[list[tuple[Chunk, Unit]], set[str]]:
    units: dict[str, Unit] = {}
    for r in conn.execute("SELECT * FROM units WHERE searchable=1"):
        units[r["unit_key"]] = Unit(
            unit_key=r["unit_key"], source_type=r["source_type"], source_id=r["source_id"], unit=r["unit"],
            number=r["number"], citation=r["citation"], title=r["title"], heading=r["heading"], text=r["text"],
            in_force_from=r["in_force_from"], tier=r["tier"], region=r["region"], insurers=json.loads(r["insurers"]),
        )
    pairs = []
    for r in conn.execute("SELECT * FROM chunks ORDER BY unit_key, ordinal"):
        c = Chunk(r["chunk_id"], r["unit_key"], r["ordinal"], r["start"], r["end"])
        pairs.append((c, units[c.unit_key]))
    vocabulary = {row[0] for row in conn.execute("SELECT word FROM sparse_vocabulary")}
    return pairs, vocabulary


def index(settings: Settings, dense: str = "auto", dense_tiers: tuple[str, ...] = DEFAULT_DENSE_TIERS,
          batch_size: int = 256, log=print, embedder=None) -> dict:
    started = time.time()
    conn = db.connect(settings.db_path)
    build_id = conn.execute("SELECT value FROM meta WHERE key='build_id'").fetchone()[0]
    pairs, vocabulary = _load(conn)
    analyzer = Analyzer(vocabulary)
    texts = [embedding_text(u, c) for c, u in pairs]

    log(f"analysing {len(pairs)} chunks (BM25, vocabulary {len(vocabulary)})")
    term_lists = [analyzer.terms(t) for t in texts]
    avgdl = sum(map(len, term_lists)) / max(len(term_lists), 1)

    use_dense = dense == "on" or (dense == "auto" and (settings.voyage_api_key or embedder))
    if dense == "on" and not (settings.voyage_api_key or embedder):
        raise RuntimeError("--dense on requires VOYAGE_API_KEY")
    vectors: dict[int, list[float]] = {}
    if use_dense:
        wanted = [i for i, (_, u) in enumerate(pairs) if u.source_type != "law" or u.tier in dense_tiers]
        embedder = embedder or VoyageEmbedder(settings.voyage_api_key, settings.voyage_model, settings.voyage_dimension,
                                              settings.voyage_base_url, EmbeddingCache(settings.embeddings_cache_path))
        log(f"embedding {len(wanted)} chunks with {embedder.profile} (cached vectors are reused)")
        result = embedder.embed([texts[i] for i in wanted], "document",
                                progress=lambda d, t: log(f"  embedded {d}/{t} new texts"))
        vectors = dict(zip(wanted, result))
    else:
        log("dense embeddings skipped (no VOYAGE_API_KEY); sparse-only index")

    client = qdrant_client(settings)
    try:
        return _upsert_and_switch(settings, client, build_id, pairs, term_lists, avgdl, vectors, dense_tiers,
                                  batch_size, started, log)
    finally:
        if settings.qdrant_path:
            client.close()  # release the embedded-mode lock


def _upsert_and_switch(settings, client, build_id, pairs, term_lists, avgdl, vectors, dense_tiers, batch_size,
                       started, log) -> dict:
    name = collection_name(settings, build_id)
    _ensure_collection(client, name, settings.voyage_dimension)
    log(f"upserting into {name}")
    for start in range(0, len(pairs), batch_size):
        points = []
        for i in range(start, min(start + batch_size, len(pairs))):
            chunk, unit = pairs[i]
            ids, weights = document_vector(term_lists[i], avgdl)
            vec: dict = {SPARSE: models.SparseVector(indices=ids, values=weights)}
            if i in vectors:
                vec[DENSE] = vectors[i]
            points.append(models.PointStruct(
                id=point_id(chunk.chunk_id),
                vector=vec,
                payload={
                    "chunk_id": chunk.chunk_id, "unit_key": unit.unit_key, "source_type": unit.source_type,
                    "source_id": unit.source_id, "tier": unit.tier, "region": unit.region,
                    "insurers": unit.insurers, "start": chunk.start, "end": chunk.end, "has_dense": i in vectors,
                },
            ))
        client.upsert(name, points=points, wait=True)
    count = client.count(name, exact=True).count
    if count != len(pairs):
        raise RuntimeError(f"collection {name} has {count} points, expected {len(pairs)}; alias not switched")

    previous = None
    for alias in client.get_aliases().aliases:
        if alias.alias_name == settings.collection_alias:
            previous = alias.collection_name
    ops = [models.CreateAliasOperation(create_alias=models.CreateAlias(collection_name=name, alias_name=settings.collection_alias))]
    if previous and previous != name:
        ops.insert(0, models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=settings.collection_alias)))
    if previous != name:
        client.update_collection_aliases(change_aliases_operations=ops)
    for c in client.get_collections().collections:
        if c.name.startswith(f"{settings.collection_alias}__") and c.name not in (name, previous):
            client.delete_collection(c.name)

    state = {
        "collection": name, "alias": settings.collection_alias, "build_id": build_id,
        "embedding_profile": settings.embedding_profile if vectors else None,
        "points": count, "dense_points": len(vectors), "avgdl": round(avgdl, 2),
        "dense_tiers": list(dense_tiers) if vectors else [], "seconds": round(time.time() - started, 1),
    }
    Path(settings.var_dir / "index-state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state
