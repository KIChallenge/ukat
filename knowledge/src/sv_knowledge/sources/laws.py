"""SozDok XML (Rechtstexte) → legal units.

The export contains exactly one (the in-force) version per legal unit; the
file name is `LAWID=GLDART=NUMBER=AMENDMENT=PUBDATE=IKRA.xml`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from lxml import etree

from ..classify import insurers_for, region_for, tier_for
from ..model import Reference, Unit

CONTAINERS = {
    "abschnitt", "liste", "ziffernliste", "literaliste", "strichliste", "aufzaehlung",
    "subliteraliste", "betragliste", "erlliste", "table", "inhaltsvz", "wechsel",
}
# A list's closing clause has its own legal text, including inline links/tails.
BLOCKS = {"ueberschrift", "absatz", "listelem", "schluss", "schlussteil", "fntext", "unterschrift", "tr"}
SKIP = {"layoutdaten", "binary", "src"}
CHAR_ELEMENTS = {"nbsp": " ", "gdash": "–", "bdash": "—", "amp": "&", "lt": "<", "gt": ">", "tab": " ", "br": " "}

UNIT_NAMES = {"PARA": "PARA", "ART": "ART", "ANL": "ANL", "ANH": "ANH", "ZIFF": "ZIFF"}

_WS = re.compile(r"\s+")


def _clean(s: str) -> str:
    return _WS.sub(" ", s.replace(" ", " ")).strip()


def _local(tag: object) -> str:
    return tag if isinstance(tag, str) else ""


def _inline_text(el: etree._Element, out: list[str]) -> None:
    """Text of an element, excluding nested block/container children (handled separately)."""
    tag = _local(el.tag)
    if tag in CHAR_ELEMENTS:
        out.append(CHAR_ELEMENTS[tag])
    elif el.text:
        out.append(el.text)
    for child in el:
        ctag = _local(child.tag)
        if ctag in SKIP:
            pass
        elif ctag in BLOCKS or ctag in CONTAINERS:
            pass  # emitted as its own block by _walk
        elif ctag == "td":
            out.append(" | ")
            _inline_text(child, out)
        else:
            _inline_text(child, out)
            if ctag in ("symbol", "gldsym"):
                out.append(" ")  # "1." / "§ 4." are followed directly by text in the markup
        if child.tail:
            out.append(child.tail)


def _walk(el: etree._Element, blocks: list[tuple[str, str]]) -> None:
    for child in el:
        tag = _local(child.tag)
        if tag in SKIP:
            continue
        if tag in BLOCKS:
            parts: list[str] = []
            _inline_text(child, parts)
            text = _clean("".join(parts)).strip(" |")
            if text:
                blocks.append((tag, text))
            _walk(child, blocks)  # nested lists inside list elements / cells
        elif tag in CONTAINERS:
            _walk(child, blocks)
        else:
            _walk(child, blocks)


def citation_for(unit: str, number: str, abbreviation: str) -> str:
    prefix = {"PARA": "§", "ART": "Art.", "ANL": "Anlage", "ANH": "Anhang", "ZIFF": "Z"}.get(unit)
    if prefix:
        return f"{prefix} {number} {abbreviation}"
    if number.startswith("KEIN-"):  # documents without a section number are cited by their name
        return abbreviation
    return f"{abbreviation} {number}"


def natural_key(number: str) -> str:
    """Sort key so that § 2 < § 2a < § 10."""
    m = re.match(r"^(\d+)(.*)$", number)
    if m:
        return f"{int(m.group(1)):06d}{m.group(2)}"
    return f"~{number}"


def parse_file(path: Path) -> tuple[Unit, list[Reference], dict]:
    parts = path.stem.split("=")
    law_id, gldart, gldnr = parts[0], parts[1], parts[2]
    tree = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    root = tree.getroot()
    meta = root.find(".//metadaten")
    a = dict(meta.attrib) if meta is not None else {}
    abbreviation = a.get("abkrvo") or law_id.replace("_", " ")
    title = a.get("titrvo") or abbreviation

    published_in = None
    pub = root.find(".//metadaten/puborgane/puborgan")
    if pub is not None and pub.get("nrpuborg"):
        p = pub.attrib
        published_in = " ".join(x for x in (p.get("puborg"), p.get("gldpuborg")) if x)
        published_in += f" Nr. {p.get('nrpuborg')}/{p.get('jahrgang', '')}".rstrip("/")

    blocks: list[tuple[str, str]] = []
    body = root.find(".//nutzdaten")
    if body is not None:
        _walk(body, blocks)

    heading = next((t for tag, t in blocks if tag == "ueberschrift"), "")
    text_parts: list[str] = []
    spans: list[tuple[int, int]] = []
    pos = 0
    for _, t in blocks:
        if text_parts:
            text_parts.append("\n")
            pos += 1
        spans.append((pos, pos + len(t)))
        text_parts.append(t)
        pos += len(t)
    text = "".join(text_parts)

    unit = UNIT_NAMES.get(gldart, "OTHER")
    number = gldnr if unit != "OTHER" else f"{gldart}-{gldnr}"
    tier, tier_reason = tier_for(law_id, a.get("dokart"))
    u = Unit(
        unit_key=f"law:{law_id}:{unit}:{number}",
        source_type="law",
        source_id=law_id,
        unit=unit,
        number=number,
        citation=citation_for(unit, gldnr if unit != "OTHER" else number, abbreviation),
        title=title,
        heading=heading,
        text=text,
        blocks=spans,
        in_force_from=a.get("ikra") or None,
        published_in=published_in,
        tier=tier,
        region=region_for(law_id),
        insurers=insurers_for(law_id),
        topics=[t.strip() for t in a.get("berkz", "").split(";") if t.strip()],
        searchable=gldart != "INH" and len(text) >= 40,
        sort_key=f"{unit}:{natural_key(gldnr)}",
        extra={"file": path.name},
    )

    refs: list[Reference] = []
    seen: set[tuple] = set()
    if body is not None:
        for link in body.iter("rvolink"):
            target_nr = link.get("gldnr")
            if not target_nr:
                continue
            target_unit = UNIT_NAMES.get(link.get("gldart", "PARA"), "OTHER")
            key = (link.get("abkrvo"), target_unit, target_nr)
            if key in seen:
                continue
            seen.add(key)
            refs.append(
                Reference(
                    unit_key=u.unit_key,
                    target_law_id=link.get("abkrvo"),  # abbreviation; resolved to law_id later
                    target_unit=target_unit,
                    target_number=target_nr,
                    label=_clean("".join(link.itertext())) or citation_for(target_unit, target_nr, link.get("abkrvo") or abbreviation),
                )
            )
    law_meta = {"law_id": law_id, "abbreviation": abbreviation, "title": title, "doc_type": a.get("dokart"),
                "tier": tier, "tier_reason": tier_reason, "region": u.region, "insurers": u.insurers}
    return u, refs, law_meta


def iter_laws(directory: Path) -> Iterator[tuple[Unit, list[Reference], dict]]:
    for path in sorted(directory.glob("*.xml")):
        yield parse_file(path)
