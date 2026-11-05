"""SQLite storage: full texts for the readers, structured EKO data, chunk map."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE laws (
  law_id TEXT PRIMARY KEY, abbreviation TEXT NOT NULL, title TEXT NOT NULL, doc_type TEXT,
  tier TEXT NOT NULL, tier_reason TEXT NOT NULL, region TEXT NOT NULL, insurers TEXT NOT NULL,
  unit_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX laws_abbreviation ON laws(abbreviation);
CREATE TABLE sources (
  source_id TEXT PRIMARY KEY, source_type TEXT NOT NULL, title TEXT NOT NULL, citation_prefix TEXT NOT NULL,
  filename TEXT NOT NULL, page_count INTEGER NOT NULL, as_of TEXT NOT NULL, region TEXT NOT NULL, insurers TEXT NOT NULL
);
CREATE TABLE units (
  unit_key TEXT PRIMARY KEY, source_type TEXT NOT NULL, source_id TEXT NOT NULL, unit TEXT NOT NULL,
  number TEXT NOT NULL, sort_key TEXT NOT NULL, citation TEXT NOT NULL, title TEXT NOT NULL, heading TEXT NOT NULL,
  in_force_from TEXT, published_in TEXT, tier TEXT, region TEXT NOT NULL, insurers TEXT NOT NULL,
  topics TEXT NOT NULL, searchable INTEGER NOT NULL, text TEXT NOT NULL, extra TEXT NOT NULL
);
CREATE INDEX units_source ON units(source_id, unit, sort_key);
CREATE TABLE refs (
  unit_key TEXT NOT NULL, target_law_id TEXT, target_unit TEXT NOT NULL, target_number TEXT NOT NULL,
  label TEXT NOT NULL, resolved_unit_key TEXT
);
CREATE INDEX refs_unit ON refs(unit_key);
CREATE TABLE chunks (
  chunk_id TEXT PRIMARY KEY, unit_key TEXT NOT NULL, ordinal INTEGER NOT NULL,
  start INTEGER NOT NULL, end INTEGER NOT NULL
);
CREATE INDEX chunks_unit ON chunks(unit_key);
CREATE TABLE medications (
  pharma_nr TEXT PRIMARY KEY, group_id TEXT NOT NULL, name TEXT NOT NULL, name_folded TEXT NOT NULL,
  box TEXT NOT NULL, codes TEXT NOT NULL, pack_size TEXT NOT NULL, kvp_cents INTEGER, divisibility TEXT,
  max_packs INTEGER, rule_text TEXT, indication_text TEXT, raw TEXT NOT NULL
);
CREATE INDEX medications_name ON medications(name_folded);
CREATE TABLE eko_codes (code TEXT PRIMARY KEY, text TEXT NOT NULL);
CREATE TABLE atc (code TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE sparse_vocabulary (word TEXT PRIMARY KEY);
CREATE TABLE benefits (benefit_id TEXT PRIMARY KEY, ordinal INTEGER NOT NULL, data TEXT NOT NULL);
CREATE TABLE forms (form_id TEXT PRIMARY KEY, data TEXT NOT NULL);
"""


def create(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run `sv-knowledge build` first")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
