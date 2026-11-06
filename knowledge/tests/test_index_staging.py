"""Offline public-index updates must preserve existing browser-document vectors."""
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3

import pytest
from qdrant_client import QdrantClient, models

SCRIPT = Path(__file__).parents[1] / "scripts" / "stage_public_index.py"
spec = importlib.util.spec_from_file_location("stage_public_index", SCRIPT)
staging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(staging)
OLD = "2222222222222222"
NEW = "1111111111111111"


def collection(build):
    return f"sv_knowledge__test-3__{build[:10]}"


def alias(client, name, target):
    client.update_collection_aliases([models.CreateAliasOperation(
        create_alias=models.CreateAlias(alias_name=name, collection_name=target))])


def aliases(client):
    return {item.alias_name: item.collection_name for item in client.get_aliases().aliases}


def points(client, name):
    records, offset = client.scroll(name, limit=100, with_payload=True, with_vectors=True)
    assert offset is None
    return [record.model_dump() for record in records]


def bundle(path, build):
    path.mkdir()
    with closing(sqlite3.connect(path / "knowledge.sqlite")) as db, db:
        db.executescript("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT); CREATE TABLE chunks (id INTEGER);")
        db.executemany("INSERT INTO meta VALUES (?,?)", [("build_id", build), ("parser_version", "5"), ("chunks", "3")])
        db.executemany("INSERT INTO chunks VALUES (?)", [(1,), (2,), (3,)])
    (path / "forms").mkdir()
    (path / "forms" / "test.pdf").write_bytes(b"PUBLIC FORM " + build.encode())
    (path / "law-tiers.tsv").write_text("public law tiers " + build)
    state = {"collection": collection(build), "alias": "sv_knowledge", "build_id": build,
             "points": 3, "dense_points": 2, "embedding_profile": "test@3"}
    (path / "index-state.json").write_text(json.dumps(state))
    with closing(QdrantClient(path=str(path / "qdrant"))) as client:
        client.create_collection(collection(build),
            vectors_config={"dense": models.VectorParams(size=3, distance=models.Distance.COSINE)},
            sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)})
        client.upsert(collection(build), [models.PointStruct(id=number,
            vector={"bm25": models.SparseVector(indices=[number], values=[1.0]),
                    **({"dense": [1.0, 0.0, 0.0]} if number != 2 else {})},
            payload={"has_dense": number != 2, "build": build, "text": f"Public {number}"}) for number in (1, 2, 3)])
        alias(client, "sv_knowledge", collection(build))
    return path


@pytest.fixture()
def bundles(tmp_path):
    source, target = bundle(tmp_path / "source", NEW), bundle(tmp_path / "target", OLD)
    (target / "private.sqlite").write_bytes(b"DO NOT REPLACE PRIVATE SQLITE")
    (target / "embeddings.sqlite").write_bytes(b"DO NOT REPLACE EMBEDDINGS")
    (target / "forms" / "obsolete.pdf").write_bytes(b"old public template")
    with closing(QdrantClient(path=str(target / "qdrant"))) as client:
        client.create_collection("sv_user_documents", vectors_config=models.VectorParams(size=2, distance=models.Distance.DOT))
        client.upsert("sv_user_documents", [models.PointStruct(id=99, vector=[0.5, 0.2],
            payload={"session": "synthetic-owner", "text": "Private synthetic document", "facts": ["synthetic"]})])
        alias(client, "private_history", "sv_user_documents")
        alias(client, "old_public_review", collection(OLD))
    return source, target


def test_stages_public_collection_and_files_preserving_private_points_and_aliases(bundles):
    source, target = bundles
    with closing(QdrantClient(path=str(target / "qdrant"))) as client:
        private, old = points(client, "sv_user_documents"), points(client, collection(OLD))
        before_aliases = aliases(client)
    with closing(QdrantClient(path=str(source / "qdrant"))) as client:
        public = points(client, collection(NEW))
        config = client.get_collection(collection(NEW)).config.params
    result = staging.stage_public_index(source, target, batch_size=2)
    assert result["build_id"] == NEW and result["points"] == 3 and result["dense_points"] == 2
    with closing(QdrantClient(path=str(target / "qdrant"))) as client:
        assert points(client, "sv_user_documents") == private
        assert points(client, collection(OLD)) == old
        assert points(client, collection(NEW)) == public
        assert aliases(client) == {**before_aliases, "sv_knowledge": collection(NEW)}
        params = client.get_collection(collection(NEW)).config.params
        assert params.vectors == config.vectors and params.sparse_vectors == config.sparse_vectors
    assert (target / "private.sqlite").read_bytes() == b"DO NOT REPLACE PRIVATE SQLITE"
    assert (target / "embeddings.sqlite").read_bytes() == b"DO NOT REPLACE EMBEDDINGS"
    assert (target / "forms" / "test.pdf").read_bytes() == (source / "forms" / "test.pdf").read_bytes()
    assert not (target / "forms" / "obsolete.pdf").exists()
    for name in ("index-state.json", "law-tiers.tsv"):
        assert (target / name).read_bytes() == (source / name).read_bytes()
    with closing(sqlite3.connect(target / "knowledge.sqlite")) as db:
        assert dict(db.execute("SELECT key,value FROM meta"))["build_id"] == NEW


@pytest.mark.parametrize("locked", ["source", "target"])
def test_active_embedded_index_is_refused_before_sqlite_replacement(bundles, locked):
    source, target = bundles
    before = (target / "knowledge.sqlite").read_bytes()
    with closing(QdrantClient(path=str((source if locked == "source" else target) / "qdrant"))):
        with pytest.raises(RuntimeError, match="already accessed"):
            staging.stage_public_index(source, target)
    assert (target / "knowledge.sqlite").read_bytes() == before
    assert json.loads((target / "index-state.json").read_text())["build_id"] == OLD


@pytest.mark.parametrize("change", ["build_id", "points", "dense_points", "alias", "sqlite_count", "parser"])
def test_inconsistent_source_metadata_is_refused_without_target_file_changes(bundles, change):
    source, target = bundles
    if change in ("sqlite_count", "parser"):
        with closing(sqlite3.connect(source / "knowledge.sqlite")) as db, db:
            db.execute("UPDATE meta SET value=? WHERE key=?", ("4", "chunks" if change == "sqlite_count" else "parser_version"))
    else:
        state = json.loads((source / "index-state.json").read_text())
        state[change] = {"build_id": "wrong", "points": 4, "dense_points": 1, "alias": "private_history"}[change]
        (source / "index-state.json").write_text(json.dumps(state))
    before = (target / "knowledge.sqlite").read_bytes()
    with pytest.raises(ValueError):
        staging.stage_public_index(source, target)
    assert (target / "knowledge.sqlite").read_bytes() == before


def test_source_with_private_collection_and_target_collision_are_refused(bundles):
    source, target = bundles
    with closing(QdrantClient(path=str(source / "qdrant"))) as client:
        client.create_collection("sv_user_documents", vectors_config=models.VectorParams(size=2, distance=models.Distance.DOT))
    with pytest.raises(ValueError, match="source"):
        staging.stage_public_index(source, target)
    with closing(QdrantClient(path=str(source / "qdrant"))) as client:
        client.delete_collection("sv_user_documents")
    with closing(QdrantClient(path=str(target / "qdrant"))) as client:
        client.create_collection(collection(NEW), vectors_config=models.VectorParams(size=3, distance=models.Distance.COSINE))
    before = (target / "knowledge.sqlite").read_bytes()
    with pytest.raises(ValueError, match="exists"):
        staging.stage_public_index(source, target)
    assert (target / "knowledge.sqlite").read_bytes() == before


def test_same_nested_or_symlinked_data_paths_are_refused(bundles):
    source, target = bundles
    nested = source / "nested"
    nested.mkdir()
    for other in (source, nested):
        with pytest.raises(ValueError):
            staging.stage_public_index(source, other)
    (target / "knowledge.sqlite").unlink()
    (target / "knowledge.sqlite").symlink_to(source / "knowledge.sqlite")
    with pytest.raises(ValueError, match="symlink"):
        staging.stage_public_index(source, target)


@pytest.mark.parametrize("name", ["knowledge.sqlite", "index-state.json", "forms"])
def test_missing_public_bundle_artifact_is_refused_before_sqlite_overwrite(bundles, name):
    source, target = bundles
    path = source / name
    shutil.rmtree(path) if path.is_dir() else path.unlink()
    before = (target / "knowledge.sqlite").read_bytes()
    with pytest.raises(ValueError):
        staging.stage_public_index(source, target)
    assert (target / "knowledge.sqlite").read_bytes() == before


def test_law_tiers_report_is_optional(bundles):
    source, target = bundles
    (source / "law-tiers.tsv").unlink()
    old_report = (target / "law-tiers.tsv").read_bytes()
    assert staging.stage_public_index(source, target)["build_id"] == NEW
    assert (target / "law-tiers.tsv").read_bytes() == old_report


@pytest.mark.parametrize("which", ["source", "target"])
def test_qdrant_metadata_symlink_is_refused_before_replacement(bundles, which):
    source, target = bundles
    root = source if which == "source" else target
    metadata = root / "qdrant" / "meta.json"
    outside = root / "other-meta.json"
    outside.write_bytes(metadata.read_bytes())
    metadata.unlink()
    metadata.symlink_to(outside)
    before = (target / "knowledge.sqlite").read_bytes()
    with pytest.raises(ValueError, match="symlink"):
        staging.stage_public_index(source, target)
    assert (target / "knowledge.sqlite").read_bytes() == before


@pytest.mark.parametrize("damage", ["count", "dense_vector"])
def test_real_source_vector_counter_mismatch_preserves_target_sqlite(bundles, damage):
    source, target = bundles
    with closing(QdrantClient(path=str(source / "qdrant"))) as client:
        if damage == "count":
            client.delete(collection(NEW), models.PointIdsList(points=[3]), wait=True)
        else:
            client.upsert(collection(NEW), [models.PointStruct(id=1,
                vector={"bm25": models.SparseVector(indices=[1], values=[1.0])}, payload={"has_dense": True})])
    before = (target / "knowledge.sqlite").read_bytes()
    with pytest.raises(ValueError, match="counter|dense"):
        staging.stage_public_index(source, target)
    assert (target / "knowledge.sqlite").read_bytes() == before
