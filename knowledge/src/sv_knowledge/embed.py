"""Voyage embeddings with batching, retries and a persistent cache.

Only public knowledge is ever sent to Voyage. Vectors are cached per
embedding profile (model@dimension) and input type, so rebuilding the
knowledge DB does not re-embed unchanged text.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from array import array
from pathlib import Path

import httpx

MAX_BATCH_TEXTS = 128
MAX_BATCH_EST_TOKENS = 90_000  # conservative: chars / 2.5


class EmbeddingError(RuntimeError):
    pass


def _est_tokens(text: str) -> int:
    return int(len(text) / 2.5) + 8


class EmbeddingCache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS embeddings (profile TEXT, input_type TEXT, text_hash TEXT, vector BLOB,"
            " PRIMARY KEY (profile, input_type, text_hash))"
        )

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get_many(self, profile: str, input_type: str, hashes: list[str]) -> dict[str, list[float]]:
        out: dict[str, list[float]] = {}
        for i in range(0, len(hashes), 500):
            part = hashes[i : i + 500]
            q = ",".join("?" * len(part))
            for h, blob in self.conn.execute(
                f"SELECT text_hash, vector FROM embeddings WHERE profile=? AND input_type=? AND text_hash IN ({q})",
                (profile, input_type, *part),
            ):
                out[h] = array("f", blob).tolist()
        return out

    def put_many(self, profile: str, input_type: str, items: list[tuple[str, list[float]]]) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO embeddings VALUES (?,?,?,?)",
            [(profile, input_type, h, array("f", v).tobytes()) for h, v in items],
        )
        self.conn.commit()


class VoyageEmbedder:
    def __init__(self, api_key: str, model: str, dimension: int, base_url: str, cache: EmbeddingCache | None = None,
                 timeout: float = 120.0):
        self.model = model
        self.dimension = dimension
        self.profile = f"{model}@{dimension}"
        self.cache = cache
        self.client = httpx.Client(base_url=base_url, timeout=timeout,
                                   headers={"Authorization": f"Bearer {api_key}"})

    def _request(self, texts: list[str], input_type: str) -> list[list[float]]:
        body = {"input": texts, "model": self.model, "input_type": input_type, "output_dimension": self.dimension}
        delay = 2.0
        for attempt in range(6):
            try:
                r = self.client.post("/embeddings", json=body)
            except httpx.TransportError:
                r = None
            if r is not None and r.status_code == 200:
                data = sorted(r.json()["data"], key=lambda d: d["index"])
                return [d["embedding"] for d in data]
            if r is not None and r.status_code == 400 and len(texts) > 1:
                mid = len(texts) // 2  # batch too large: split
                return self._request(texts[:mid], input_type) + self._request(texts[mid:], input_type)
            if r is not None and r.status_code not in (429, 500, 502, 503, 504):
                raise EmbeddingError(f"Voyage request failed with HTTP {r.status_code}")
            time.sleep(delay)
            delay = min(delay * 2, 60)
        raise EmbeddingError("Voyage request failed after retries")

    def embed(self, texts: list[str], input_type: str, progress=None) -> list[list[float]]:
        hashes = [EmbeddingCache.key(t) for t in texts]
        cached = self.cache.get_many(self.profile, input_type, hashes) if self.cache else {}
        missing = [(h, t) for h, t in zip(hashes, texts) if h not in cached]
        missing = list(dict(missing).items())  # de-duplicate identical texts
        batch: list[tuple[str, str]] = []
        tokens = 0
        done = 0

        def flush() -> None:
            nonlocal batch, tokens, done
            if not batch:
                return
            vectors = self._request([t for _, t in batch], input_type)
            items = list(zip([h for h, _ in batch], vectors))
            if self.cache:
                self.cache.put_many(self.profile, input_type, items)
            cached.update(items)
            done += len(batch)
            if progress:
                progress(done, len(missing))
            batch, tokens = [], 0

        for h, t in missing:
            est = _est_tokens(t)
            if batch and (len(batch) >= MAX_BATCH_TEXTS or tokens + est > MAX_BATCH_EST_TOKENS):
                flush()
            batch.append((h, t))
            tokens += est
        flush()
        return [cached[h] for h in hashes]
