"""Public PDF sources (ÖGK service guide, fee schedules) → one unit per PDF page."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from ..model import Unit


@dataclass(frozen=True)
class PdfSource:
    source_id: str
    source_type: str  # guide | fee_schedule
    path: str  # relative to the data dir
    title: str
    citation_prefix: str
    as_of: str
    region: str = "at"
    insurers: list[str] = field(default_factory=list)
    layout: str = "columns"  # columns (magazine spreads) | rows (tables)


PDF_SOURCES: list[PdfSource] = [
    PdfSource(
        "oegk_serviceratgeber_2026", "guide",
        "Leistungskataloge/Serviceratgeber-2026_Broschuere_A5_OEAM_99-19_klein_korr.pdf",
        "Die ÖGK im Überblick – Leistungen und Services 2026", "ÖGK Serviceratgeber 2026",
        as_of="2026-01-01", insurers=["oegk"], layout="columns",
    ),
    PdfSource(
        "oegk_honorarordnung_stmk_2025", "fee_schedule",
        "Leistungskataloge/ÖGK Honorarordnung-fuer-Vertragsaerzte-und-Vertragsgruppenpraxen.pdf",
        "Honorarordnung für Einzelvertragsärzte und Vertragsgruppenpraxen (Steiermark)", "Honorarordnung Steiermark",
        as_of="2025-01-01", region="steiermark", layout="rows",
    ),
    PdfSource(
        "zahnaerzte_honorarordnung_2026", "fee_schedule",
        "Leistungskataloge/Zahnärzte Honorarordnung_2026_aktuellste_Version_MAI_070526.pdf",
        "Honorarordnungen & Honorartarife für Vertragszahnärzt:innen 2026", "Zahnärztliche Honorarordnung 2026",
        as_of="2026-01-01", layout="rows",
    ),
]

_CREDIT = re.compile(r"(stock\.adobe\.com|istockphoto|shutterstock|^©|^Foto:)", re.I)
_PAGE_NO = re.compile(r"^\d{1,3}$")
_RULE_LINE = re.compile(r"[=_\-]{5,}")
# Join "Rehabilita-\ntion" but keep "Kranken- und Unfallversicherung".
_HYPHEN = re.compile(r"(\w)-\n(?!(?:und|oder|bzw|sowie|bis)\b)(?=[a-zäöüß])")
_BULLET = re.compile(r"^\s*[\ty•▪]\s+", re.M)


def resolve_path(data_dir: Path, rel: str) -> Path:
    """Find a file even if the on-disk name uses another Unicode normalisation."""
    direct = data_dir / rel
    if direct.exists():
        return direct
    target = unicodedata.normalize("NFC", rel)
    for p in data_dir.rglob("*"):
        if unicodedata.normalize("NFC", str(p.relative_to(data_dir))) == target:
            return p
    raise FileNotFoundError(rel)


_CONJUNCTION = re.compile(r"^(und|oder|bzw|sowie|bis)\b")


def merge_continuations(paragraphs: list[str]) -> list[str]:
    """Join text that PyMuPDF split into separate blocks mid-sentence or mid-word."""
    out: list[str] = []
    for p in paragraphs:
        if out and p[:1].islower():
            prev = out[-1]
            if re.search(r"\w-$", prev) and not _CONJUNCTION.match(p):
                out[-1] = prev[:-1] + p
            else:
                out[-1] = f"{prev} {p}"
        else:
            out.append(p)
    return out


def clean_block(text: str) -> str:
    text = text.replace(" ", " ").replace("­\n", "").replace("­", "")
    text = _RULE_LINE.sub("", text)
    text = _HYPHEN.sub(r"\1", text)
    text = _BULLET.sub("• ", text)
    lines = [ln.strip() for ln in text.split("\n")]
    out: list[str] = []
    for ln in lines:
        if not ln:
            continue
        if out and not ln.startswith("• ") and not out[-1].endswith((":",)):
            out[-1] = f"{out[-1]} {ln}"
        else:
            out.append(ln)
    return "\n".join(out).strip()


def order_column_blocks(blocks: list[tuple[float, float, float, float, str]], page_width: float) -> list[str]:
    """Reading order for magazine layouts: halves (spreads) → columns → top-to-bottom."""
    spread = page_width > 600
    halves: dict[int, list] = {}
    for b in blocks:
        half = int(b[0] >= page_width / 2) if spread else 0
        halves.setdefault(half, []).append(b)
    ordered: list[str] = []
    for half in sorted(halves):
        items = sorted(halves[half], key=lambda b: b[0])
        columns: list[list] = []
        for b in items:
            if columns and b[0] - columns[-1][0][0] < 60:
                columns[-1].append(b)
            else:
                columns.append([b])
        for col in columns:
            for b in sorted(col, key=lambda b: b[1]):
                ordered.append(b[4])
    return ordered


def _page_text(page: pymupdf.Page, layout: str) -> tuple[str, list[str]]:
    width, height = page.rect.width, page.rect.height
    page_numbers: list[str] = []
    kept: list[tuple[float, float, float, float, str]] = []
    for x0, y0, x1, y1, text, _no, typ in page.get_text("blocks"):
        if typ != 0 or not text.strip():
            continue
        stripped = text.strip()
        if _CREDIT.search(stripped) or (x1 - x0) < 15:
            continue
        lines = [ln.strip() for ln in stripped.split("\n") if ln.strip()]
        if (y1 < 50 or y0 > height - 40) and len(lines) <= 6:
            # running header/footer: keep the printed page numbers, drop the rest
            page_numbers += [ln for ln in lines if _PAGE_NO.match(ln)]
            continue
        if _PAGE_NO.match(stripped):
            page_numbers.append(stripped)
            continue
        kept.append((x0, y0, x1, y1, text))
    if layout == "columns":
        texts = order_column_blocks(kept, width)
    else:
        texts = [b[4] for b in sorted(kept, key=lambda b: (round(b[1] / 4), b[0]))]
    lines: list[str] = []
    for t in texts:
        cleaned = clean_block(t)
        if cleaned:
            lines.extend(cleaned.split("\n"))
    return "\n".join(merge_continuations(lines)), page_numbers


def iter_pdf_units(data_dir: Path, source: PdfSource) -> Iterator[Unit]:
    doc = pymupdf.open(resolve_path(data_dir, source.path))
    for index, page in enumerate(doc, start=1):
        text, numbers = _page_text(page, source.layout)
        printed = "–".join(dict.fromkeys(numbers)) if numbers else ""
        blocks, pos = [], 0
        for para in text.split("\n"):
            blocks.append((pos, pos + len(para)))
            pos += len(para) + 1
        citation = f"{source.citation_prefix}, S. {printed}" if printed else f"{source.citation_prefix}, PDF-Seite {index}"
        yield Unit(
            unit_key=f"page:{source.source_id}:{index}",
            source_type=source.source_type,
            source_id=source.source_id,
            unit="PAGE",
            number=str(index),
            citation=citation,
            title=source.title,
            text=text,
            blocks=blocks,
            in_force_from=source.as_of,
            region=source.region,
            insurers=list(source.insurers),
            searchable=len(text) >= 40,
            sort_key=f"PAGE:{index:05d}",
            extra={"printed_pages": printed, "page_count": doc.page_count, "as_of": source.as_of},
        )
