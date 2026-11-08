"""Stage a public release into an INACTIVE copy of an existing SV_VAR_DIR.

Never run against production or a running index. Both embedded Qdrant stores
must be closed; their exclusive client locks are held throughout this operation.
Only the public alias/files change. On any failure discard the staging copy.
No environment, remote Qdrant, model, embedding or deployment services are used.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from qdrant_client import QdrantClient, models

PUBLIC_ALIAS = "sv_knowledge"


def _paths(source, target):
    source, target = Path(source).resolve(strict=True), Path(target).resolve(strict=True)
    if source == target or source.is_relative_to(target) or target.is_relative_to(source):
        raise ValueError("source and target must be different, non-nested directories")
    for root in (source, target):
        if not root.is_dir():
            raise ValueError("source and target must already exist as directories")
        for name in ("qdrant", "knowledge.sqlite", "forms", "index-state.json", "law-tiers.tsv"):
            if (root / name).is_symlink():
                raise ValueError(f"symlink not allowed for public artifact: {name}")
        if any(path.is_symlink() for path in (root / "qdrant").rglob("*")):
            raise ValueError("symlink not allowed inside an embedded Qdrant store")
        if not (root / "qdrant" / "meta.json").is_file() or not (root / "knowledge.sqlite").is_file():
            raise ValueError("source and target must contain existing SQLite and embedded Qdrant stores")
    if not (source / "index-state.json").is_file():
        raise ValueError("source public index-state artifact is missing")
    if not (source / "forms").is_dir() or any(path.is_symlink() for path in (source / "forms").rglob("*")):
        raise ValueError("source forms must be a directory without symlinks")
    if any((target / f"knowledge.sqlite{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("target SQLite has journal files; prepare a consistent inactive copy first")
    return source, target


def _state(source, db):
    state = json.loads((source / "index-state.json").read_text(encoding="utf-8"))
    if not isinstance(state, dict):
        raise ValueError("source index-state must be an object")
    meta = dict(db.execute("SELECT key,value FROM meta"))
    build, name = meta.get("build_id"), state.get("collection")
    if (not isinstance(build, str) or len(build) < 10 or state.get("build_id") != build
            or meta.get("parser_version") != "5" or state.get("alias") != PUBLIC_ALIAS
            or not isinstance(name, str) or not name.startswith(f"{PUBLIC_ALIAS}__")
            or not name.endswith(f"__{build[:10]}")):
        raise ValueError("source build, parser, public collection or alias mismatch")
    count = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
    if (type(state.get("points")) is not int or state["points"] != count or count <= 0
            or str(count) != meta.get("chunks") or type(state.get("dense_points")) is not int
            or not 0 <= state["dense_points"] <= count):
        raise ValueError("source SQLite/index-state counters mismatch")
    return state


def _aliases(client):
    return {alias.alias_name: alias.collection_name for alias in client.get_aliases().aliases}


def _collections(client):
    return {collection.name for collection in client.get_collections().collections}


def _counts(client, name):
    dense = models.Filter(must=[models.FieldCondition(key="has_dense", match=models.MatchValue(value=True))])
    return client.count(name, exact=True).count, client.count(name, count_filter=dense, exact=True).count


def _copy_public_files(source, target, source_db):
    with tempfile.TemporaryDirectory(prefix=".public-stage-", dir=target) as temporary:
        work = Path(temporary)
        with closing(sqlite3.connect(work / "knowledge.sqlite")) as destination:
            source_db.backup(destination)
        shutil.copystat(source / "knowledge.sqlite", work / "knowledge.sqlite")
        shutil.copytree(source / "forms", work / "forms")
        files = ["knowledge.sqlite", "index-state.json"]
        if (source / "law-tiers.tsv").is_file():
            files.append("law-tiers.tsv")
        for name in files[1:]:
            shutil.copy2(source / name, work / name)
        for name in files:
            os.replace(work / name, target / name)
        if (target / "forms").exists():
            shutil.rmtree(target / "forms")
        os.replace(work / "forms", target / "forms")


def stage_public_index(source, target, *, batch_size=256):
    """Modify only an offline staging copy; preserve all previous collections."""
    source, target = _paths(source, target)
    if type(batch_size) is not int or not 1 <= batch_size <= 1000:
        raise ValueError("batch_size must be between 1 and 1000")
    with closing(sqlite3.connect((source / "knowledge.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")  # Keep the validated SQLite snapshot for the eventual backup.
        state = _state(source, db)
        name, expected = state["collection"], (state["points"], state["dense_points"])
        # Opening both local clients acquires their exclusive locks BEFORE any target replacement.
        with closing(QdrantClient(path=str(source / "qdrant"))) as src, closing(QdrantClient(path=str(target / "qdrant"))) as dst:
            if _collections(src) != {name} or _aliases(src) != {PUBLIC_ALIAS: name}:
                raise ValueError("source must contain exactly the declared public collection and alias")
            if _counts(src, name) != expected:
                raise ValueError("source Qdrant counters mismatch")
            old_names, old_aliases = _collections(dst), _aliases(dst)
            if name in old_names or name in old_aliases:
                raise ValueError("target collection or alias already exists")
            if old_aliases.get(PUBLIC_ALIAS) not in old_names:
                raise ValueError("target must be an existing index with the public alias")
            params = src.get_collection(name).config.params
            if not isinstance(params.vectors, dict) or "dense" not in params.vectors or "bm25" not in (params.sparse_vectors or {}):
                raise ValueError("source lacks public dense/sparse vector configuration")
            dst.create_collection(name, vectors_config=params.vectors, sparse_vectors_config=params.sparse_vectors)
            offset, copied, dense = None, 0, 0
            while True:
                records, next_offset = src.scroll(name, limit=batch_size, offset=offset, with_payload=True, with_vectors=True)
                for record in records:
                    if not isinstance(record.vector, dict) or "bm25" not in record.vector:
                        raise ValueError("source point lacks public sparse vectors")
                    has_dense = "dense" in record.vector
                    if (record.payload or {}).get("has_dense") is not has_dense:
                        raise ValueError("source dense vector/payload mismatch")
                    dense += has_dense
                if records:
                    dst.upsert(name, [models.PointStruct(id=r.id, vector=r.vector, payload=r.payload) for r in records], wait=True)
                copied += len(records)
                if next_offset is None:
                    break
                if not records or next_offset == offset or copied >= expected[0]:
                    raise ValueError("source scroll made no valid progress")
                offset = next_offset
            if (copied, dense) != expected or _counts(dst, name) != expected:
                raise ValueError("staged collection counters mismatch")
            _copy_public_files(source, target, db)
            dst.update_collection_aliases([
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=PUBLIC_ALIAS)),
                models.CreateAliasOperation(create_alias=models.CreateAlias(alias_name=PUBLIC_ALIAS, collection_name=name)),
            ])
            if _collections(dst) != old_names | {name} or _aliases(dst) != {**old_aliases, PUBLIC_ALIAS: name}:
                raise RuntimeError("staged aliases or collections failed preservation check; discard staging copy")
    return {key: state[key] for key in ("build_id", "collection", "points", "dense_points")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Closed, public-only parser-5 release bundle")
    parser.add_argument("--target", type=Path, required=True, help="INACTIVE disposable copy of the existing SV_VAR_DIR")
    args = parser.parse_args()
    print(json.dumps(stage_public_index(args.source, args.target), sort_keys=True))


if __name__ == "__main__":
    main()
