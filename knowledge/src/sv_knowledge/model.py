"""Shared in-memory records produced by the source parsers."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Unit:
    """One native read unit (a legal section, a PDF page, an EKO entry).

    `text` is the canonical text served by the readers; chunk offsets and
    `blocks` are Unicode-character offsets into it.
    """

    unit_key: str
    source_type: str  # law | guide | fee_schedule | eko
    source_id: str  # law_id, pdf source_id or "eko"
    unit: str  # PARA | ART | ANL | ANH | ZIFF | OTHER | PAGE | ENTRY
    number: str
    citation: str
    title: str
    text: str
    blocks: list[tuple[int, int]] = field(default_factory=list)
    heading: str = ""
    in_force_from: str | None = None
    published_in: str | None = None
    tier: str | None = None
    region: str = "at"
    insurers: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    searchable: bool = True
    sort_key: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class Reference:
    unit_key: str
    target_law_id: str | None
    target_unit: str
    target_number: str
    label: str


@dataclass
class Chunk:
    chunk_id: str
    unit_key: str
    ordinal: int
    start: int
    end: int
