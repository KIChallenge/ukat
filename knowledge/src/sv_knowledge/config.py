"""Runtime configuration, read from environment variables (optionally a .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]  # .../knowledge


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines, existing environment wins."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    var_dir: Path
    db_path: Path
    embeddings_cache_path: Path
    qdrant_url: str
    collection_alias: str
    voyage_api_key: str | None
    voyage_model: str
    voyage_dimension: int
    voyage_base_url: str

    @property
    def embedding_profile(self) -> str:
        return f"{self.voyage_model}@{self.voyage_dimension}"


def load_settings() -> Settings:
    _load_dotenv(PACKAGE_ROOT / ".env")
    var_dir = Path(os.environ.get("SV_VAR_DIR", PACKAGE_ROOT / "var"))
    return Settings(
        data_dir=Path(os.environ.get("SV_DATA_DIR", PACKAGE_ROOT.parents[1] / "data")),
        var_dir=var_dir,
        db_path=Path(os.environ.get("SV_DB_PATH", var_dir / "knowledge.sqlite")),
        embeddings_cache_path=Path(os.environ.get("SV_EMBEDDINGS_CACHE", var_dir / "embeddings.sqlite")),
        qdrant_url=os.environ.get("QDRANT_URL", "http://localhost:6343"),
        collection_alias=os.environ.get("SV_COLLECTION_ALIAS", "sv_knowledge"),
        voyage_api_key=os.environ.get("VOYAGE_API_KEY") or None,
        voyage_model=os.environ.get("VOYAGE_MODEL", "voyage-4-large"),
        voyage_dimension=int(os.environ.get("VOYAGE_DIMENSION", "1024")),
        voyage_base_url=os.environ.get("VOYAGE_BASE_URL", "https://api.voyageai.com/v1"),
    )
