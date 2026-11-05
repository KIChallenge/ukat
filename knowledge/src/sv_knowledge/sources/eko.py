"""Erstattungskodex (EKO) text files → medication rows + searchable rule units.

medikament.txt is fixed-width ISO-8859-1. Column positions were measured on
the 2026-09 export (0-based, end-exclusive):

    0:7   pharma number          9:15  product group (same for all packs)
    18:118 name                  118   box (G = green, Y = yellow)
    120:124 codes (RE1/RE2/IND/specialist groups/age limits/L3 …)
    124:132 pack size            132:141 KVP in euro cents (excl. VAT)
    156:160 divisibility (T2/T4) 162:166 max. number of original packs

Columns 141:151, 160:162 and 166: are not explained by the provided legend;
they are kept in `raw` and never exposed as facts.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from ..model import Unit

# Legend: "Zeichenerklärungen und Abkürzungen" (EKO 1/2024).
CODE_TEXTS: dict[str, str] = {
    "RE1": "Abgabe erst nach ärztlicher Bewilligung des chef- und kontrollärztlichen Dienstes.",
    "RE2": "Bewilligung kann durch nachfolgende Kontrolle der bestimmten Verwendung ersetzt werden (Dokumentation erforderlich).",
    "IND": "Nur für die angegebenen Voraussetzungen im EKO; Vermerk IND am Rezept durch die verordnende Ärztin bzw. den verordnenden Arzt.",
    "F2J": "Grüner Bereich nur für Kinder bis zum vollendeten 2. Lebensjahr.",
    "F6J": "Grüner Bereich nur für Kinder bis zum vollendeten 6. Lebensjahr.",
    "F14": "Grüner Bereich nur für Kinder und Jugendliche bis zum vollendeten 14. Lebensjahr.",
    "A": "Fachgruppe Lungenkrankheiten.",
    "Au": "Fachgruppe Augenheilkunde.",
    "D": "Fachgruppe Haut- und Geschlechtskrankheiten.",
    "F": "Fachgruppe Frauenheilkunde und Geburtshilfe.",
    "K": "Fachgruppe Kinderheilkunde.",
    "L": "Fachgruppe Hals-, Nasen- und Ohrenkrankheiten.",
    "N": "Fachgruppe Neurologie bzw. Neurologie und Psychiatrie bzw. Neuropädiatrie.",
    "P": "Fachgruppe Psychiatrie bzw. Kinder- und Jugendpsychiatrie.",
    "R": "Fachgruppe Radiologie.",
    "U": "Fachgruppe Urologie.",
    "SG": "Unterliegt den strengen Abgabebestimmungen für Suchtgifte.",
}
SPECIALIST_NOTE = (
    "Nach gesicherter Diagnostik und Therapiekonzept der angegebenen Fachgruppe kann auch eine Ärztin bzw. "
    "ein Arzt für Allgemeinmedizin verordnen."
)
_LONG_TERM = re.compile(r"^L(\d{1,2})$")
_SPECIALIST_GROUPS = ("Au", "A", "D", "F", "K", "L", "N", "P", "R", "U")


def normalize_codes(raw: list[str]) -> list[str]:
    """Split run-together specialist groups ("KNP" → K, N, P) when every part is a known group."""
    out: list[str] = []
    for code in raw:
        if code_text(code) is not None:
            out.append(code)
            continue
        parts, rest = [], code
        while rest:
            group = next((g for g in _SPECIALIST_GROUPS if rest.startswith(g)), None)
            if group is None:
                break
            parts.append(group)
            rest = rest[len(group):]
        out.extend(parts if not rest and parts else [code])
    return out


def code_text(code: str) -> str | None:
    if code in CODE_TEXTS:
        return CODE_TEXTS[code]
    m = _LONG_TERM.match(code)
    if m:
        return f"Langzeitbewilligung für {m.group(1)} Monate möglich."
    return None


@dataclass
class Medication:
    pharma_nr: str
    group_id: str
    name: str
    box: str  # green | yellow | unknown
    codes: list[str]
    pack_size: str
    kvp_cents: int | None
    divisibility: str | None
    max_packs: int | None
    rule_text: str | None
    indication_text: str | None
    raw: str


def _read_keyed_texts(path: Path) -> dict[str, str]:
    """`|0003582|;|text|` lines (the _v2 files: ASCII with HTML entities)."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="latin-1").splitlines():
        m = re.match(r"^\|(\d{7})\|;\|(.*)\|\s*$", line)
        if not m:
            continue
        text = html.unescape(m.group(2).replace("<br />", "\n").replace("<br/>", "\n"))
        out[m.group(1)] = re.sub(r"<[^>]+>", "", text).strip()
    return out


def _int_or_none(s: str) -> int | None:
    s = s.strip()
    return int(s) if s.isdigit() else None


def parse_medications(directory: Path) -> list[Medication]:
    rules = _read_keyed_texts(directory / "regeltext_v2.txt")
    indications = _read_keyed_texts(directory / "indtext_v2.txt")
    meds: list[Medication] = []
    for line in (directory / "medikament.txt").read_text(encoding="latin-1").splitlines():
        if len(line) < 140 or not line[:7].isdigit():
            continue
        pharma = line[0:7]
        box = {"G": "green", "Y": "yellow"}.get(line[118:119], "unknown")
        meds.append(
            Medication(
                pharma_nr=pharma,
                group_id=line[9:15].strip(),
                name=line[18:118].strip(),
                box=box,
                codes=normalize_codes(line[120:124].split()),
                pack_size=re.sub(r"(\d)([A-Za-z])", r"\1 \2", line[124:132].strip()),
                kvp_cents=_int_or_none(line[132:141]),
                divisibility=line[156:160].strip() or None,
                max_packs=_int_or_none(line[162:166]),
                rule_text=rules.get(pharma),
                indication_text=indications.get(pharma),
                raw=line.rstrip(),
            )
        )
    return meds


# ATC levels: A | A02 | A02B | A02BC | A02BC02; the name follows without separator.
_ATC_LEVELS = [(7, re.compile(r"^[A-Z]\d\d[A-Z][A-Z]\d\d$")), (5, re.compile(r"^[A-Z]\d\d[A-Z][A-Z]$")),
               (4, re.compile(r"^[A-Z]\d\d[A-Z]$")), (3, re.compile(r"^[A-Z]\d\d$")), (1, re.compile(r"^[A-Z]$"))]


def split_atc_line(line: str) -> tuple[str, str] | None:
    line = line.rstrip()
    for n, pattern in _ATC_LEVELS:
        code, rest = line[:n], line[n:]
        if pattern.match(code) and rest and not rest[0].islower():
            return code, rest.strip()
    return None


def parse_atc(directory: Path) -> list[tuple[str, str]]:
    out: dict[str, str] = {}
    for line in (directory / "atccode.txt").read_text(encoding="latin-1").splitlines():
        parsed = split_atc_line(line)
        if parsed:
            out.setdefault(*parsed)
    return list(out.items())


def iter_eko_units(meds: list[Medication], as_of: str) -> Iterator[Unit]:
    """Searchable units: one per product group and identical rule/indication text."""
    groups: dict[tuple, list[Medication]] = {}
    for m in meds:
        if not (m.rule_text or m.indication_text):
            continue
        groups.setdefault((m.group_id, m.box, tuple(m.codes), m.rule_text, m.indication_text), []).append(m)
    for (group_id, box, codes, rule, indication), items in groups.items():
        first = items[0]
        packs = ", ".join(dict.fromkeys(i.pack_size for i in items))
        box_label = {"green": "Grüner Bereich", "yellow": "Gelber Bereich"}.get(box, "Bereich unbekannt")
        lines = [f"{first.name} ({packs}) – {box_label}" + (f" ({', '.join(codes)})" if codes else "")]
        if indication:
            lines.append(f"Voraussetzungen (IND): {indication}")
        if rule:
            lines.append(f"Regeltext: {rule}")
        text = "\n".join(lines)
        blocks, pos = [], 0
        for ln in lines:
            blocks.append((pos, pos + len(ln)))
            pos += len(ln) + 1
        yield Unit(
            unit_key=f"eko:{first.pharma_nr}",
            source_type="eko",
            source_id="eko",
            unit="ENTRY",
            number=first.pharma_nr,
            citation=f"Erstattungskodex: {first.name}",
            title="Erstattungskodex (EKO)",
            text=text,
            blocks=blocks,
            in_force_from=as_of,
            searchable=True,
            sort_key=f"ENTRY:{first.pharma_nr}",
            extra={"pharma_nrs": [i.pharma_nr for i in items], "group_id": group_id},
        )
