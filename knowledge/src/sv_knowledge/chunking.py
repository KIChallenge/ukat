"""Structure-aware chunking.

Chunks never cross native read units and are exact substrings of the unit
text, so a search hit maps directly to a contract text window
(offset / next_offset / total_chars).
"""

from __future__ import annotations

import re

from .model import Chunk, Unit

TARGET_CHARS = 1200
MAX_CHARS = 2000

_SENTENCE_END = re.compile(r"(?<=[.;:!?])\s+(?=[A-ZÄÖÜ§(0-9])")


def _split_long(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Split one oversized block at sentence ends, falling back to whitespace."""
    pieces: list[tuple[int, int]] = []
    cur = start
    while end - cur > MAX_CHARS:
        window = text[cur : cur + MAX_CHARS]
        cut = None
        for m in _SENTENCE_END.finditer(window):
            if m.start() >= TARGET_CHARS // 2:
                cut = m.end()
                if m.start() >= TARGET_CHARS:
                    break
        if cut is None:
            ws = window.rfind(" ", TARGET_CHARS // 2)
            cut = ws + 1 if ws > 0 else MAX_CHARS
        pieces.append((cur, cur + cut))
        cur += cut
    if cur < end:
        pieces.append((cur, end))
    return pieces


def chunk_unit(unit: Unit) -> list[Chunk]:
    text = unit.text
    if not text.strip():
        return []
    blocks = unit.blocks or [(0, len(text))]
    spans: list[tuple[int, int]] = []
    for s, e in blocks:
        spans.extend(_split_long(text, s, e) if e - s > MAX_CHARS else [(s, e)])

    chunks: list[tuple[int, int]] = []
    cur_start, cur_end = spans[0]
    for s, e in spans[1:]:
        if e - cur_start <= TARGET_CHARS or (cur_end - cur_start < TARGET_CHARS // 3 and e - cur_start <= MAX_CHARS):
            cur_end = e
        else:
            chunks.append((cur_start, cur_end))
            cur_start, cur_end = s, e
    chunks.append((cur_start, cur_end))

    return [
        Chunk(chunk_id=f"{unit.unit_key}#{i}", unit_key=unit.unit_key, ordinal=i, start=s, end=e)
        for i, (s, e) in enumerate(chunks)
        if text[s:e].strip()
    ]


def embedding_text(unit: Unit, chunk: Chunk) -> str:
    """Text sent to the embedder / BM25: context header + exact chunk text."""
    header = " – ".join(p for p in (unit.title, unit.citation, unit.heading) if p)
    return f"{header}\n{unit.text[chunk.start:chunk.end]}"
