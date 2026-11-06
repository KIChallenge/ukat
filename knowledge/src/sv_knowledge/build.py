"""`sv-knowledge build`: parse all public sources into the SQLite knowledge DB."""

from __future__ import annotations

import datetime as dt
import hashlib
import time
from collections import Counter
from pathlib import Path

from . import catalog, db
from .chunking import chunk_unit
from .model import Reference, Unit
from .sources import eko, laws, pdfs
from .sparse import build_vocabulary

PARSER_VERSION = "5"

LAW_DIR = "Rechtstexte"
EKO_DIR = "Medikamenten Erstattungskodex"


def _build_id(data_dir: Path, catalog_dir: Path) -> str:
    h = hashlib.sha256(PARSER_VERSION.encode())
    for p in sorted(catalog_dir.glob("*.yaml")):
        h.update(p.read_bytes())
    for p in sorted(catalog_dir.glob("forms/*.yaml")):
        h.update(p.read_bytes())
    for sub in (LAW_DIR, EKO_DIR, "Leistungskataloge", "Anträge und Formulare"):
        for p in sorted((data_dir / sub).glob("*")):
            st = p.stat()
            h.update(f"{p.name}:{st.st_size}:{int(st.st_mtime)}".encode())
    return h.hexdigest()[:16]


def _insert_units(conn, units: list[Unit]) -> None:
    conn.executemany(
        "INSERT INTO units VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (u.unit_key, u.source_type, u.source_id, u.unit, u.number, u.sort_key, u.citation, u.title, u.heading,
             u.in_force_from, u.published_in, u.tier, u.region, db.dumps(u.insurers), db.dumps(u.topics),
             int(u.searchable), u.text, db.dumps(u.extra))
            for u in units
        ],
    )


def build(data_dir: Path, db_path: Path, var_dir: Path, catalog_dir: Path, log=print) -> dict:
    started = time.time()
    if not (data_dir / LAW_DIR).is_dir():
        raise FileNotFoundError(f"{data_dir / LAW_DIR} not found; extract the data zips into {data_dir}")
    tmp = db_path.with_name(db_path.name + ".tmp")
    conn = db.create(tmp)
    stats: Counter[str] = Counter()

    # --- laws -----------------------------------------------------------
    law_units: list[Unit] = []
    refs: list[Reference] = []
    law_meta: dict[str, dict] = {}
    for unit, unit_refs, meta in laws.iter_laws(data_dir / LAW_DIR):
        law_units.append(unit)
        refs.extend(unit_refs)
        m = law_meta.setdefault(meta["law_id"], {**meta, "unit_count": 0})
        m["unit_count"] += 1
    log(f"laws: {len(law_meta)} laws, {len(law_units)} units")
    conn.executemany(
        "INSERT INTO laws VALUES (?,?,?,?,?,?,?,?,?)",
        [(m["law_id"], m["abbreviation"], m["title"], m["doc_type"], m["tier"], m["tier_reason"], m["region"],
          db.dumps(m["insurers"]), m["unit_count"]) for m in law_meta.values()],
    )
    _insert_units(conn, law_units)

    by_abbreviation = {m["abbreviation"]: lid for lid, m in law_meta.items()}
    unit_keys = {u.unit_key for u in law_units}
    resolved = 0
    rows = []
    for r in refs:
        source_law = r.unit_key.split(":")[1]
        target_law = by_abbreviation.get(r.target_law_id) if r.target_law_id else source_law
        number = r.target_number if r.target_unit != "OTHER" else None
        key = f"law:{target_law}:{r.target_unit}:{number}" if target_law and number else None
        if key not in unit_keys:
            key = None
        resolved += key is not None
        rows.append((r.unit_key, target_law, r.target_unit, r.target_number, r.label, key))
    conn.executemany("INSERT INTO refs VALUES (?,?,?,?,?,?)", rows)
    log(f"references: {len(rows)} ({resolved} resolved to indexed units)")

    # --- PDFs -----------------------------------------------------------
    pdf_units: list[Unit] = []
    for src in pdfs.PDF_SOURCES:
        units = list(pdfs.iter_pdf_units(data_dir, src))
        pdf_units.extend(units)
        conn.execute(
            "INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
            (src.source_id, src.source_type, src.title, src.citation_prefix, Path(src.path).name, len(units),
             src.as_of, src.region, db.dumps(src.insurers)),
        )
        log(f"pdf {src.source_id}: {len(units)} pages")
    _insert_units(conn, pdf_units)

    # --- EKO ------------------------------------------------------------
    eko_dir = data_dir / EKO_DIR
    meds = eko.parse_medications(eko_dir)
    eko_as_of = dt.date.fromtimestamp((eko_dir / "medikament.txt").stat().st_mtime).isoformat()
    conn.executemany(
        "INSERT INTO medications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(m.pharma_nr, m.group_id, m.name, m.name.lower(), m.box, db.dumps(m.codes), m.pack_size, m.kvp_cents,
          m.divisibility, m.max_packs, m.rule_text, m.indication_text, m.raw) for m in meds],
    )
    codes = sorted({c for m in meds for c in m.codes})
    conn.executemany("INSERT INTO eko_codes VALUES (?,?)",
                     [(c, eko.code_text(c)) for c in codes if eko.code_text(c)])
    unknown_codes = [c for c in codes if not eko.code_text(c)]
    conn.executemany("INSERT INTO atc VALUES (?,?)", eko.parse_atc(eko_dir))
    eko_units = list(eko.iter_eko_units(meds, eko_as_of))
    _insert_units(conn, eko_units)
    log(f"eko: {len(meds)} medications, {len(eko_units)} searchable rule units, unknown codes: {unknown_codes}")

    # --- curated catalogue (benefits, forms) ---------------------------
    from .forms.registry import load_registry
    from .sources.pdfs import resolve_path

    forms = load_registry(catalog_dir, data_dir)  # raises unless every PDF field is assigned and mapped validly
    template_dir = var_dir / "forms"
    template_dir.mkdir(parents=True, exist_ok=True)
    for fid, form in forms.items():
        (template_dir / f"{fid}.pdf").write_bytes(resolve_path(data_dir, form["file"]).read_bytes())
    resolver = catalog.RefResolver({u.unit_key: (u.citation, u.source_type) for u in law_units + pdf_units}, forms)
    benefits = catalog.load_benefits(catalog_dir, resolver)  # raises on any unresolved reference
    conn.executemany("INSERT INTO benefits VALUES (?,?,?)",
                     [(b["benefit_id"], i, db.dumps(b)) for i, b in enumerate(benefits)])
    conn.executemany("INSERT INTO forms VALUES (?,?)", [(fid, db.dumps(f)) for fid, f in forms.items()])
    benefit_units = [catalog.benefit_unit(b) for b in benefits]
    names = {b["benefit_id"]: b["name"] for b in benefits}
    form_units = [catalog.form_unit(f, names) for f in forms.values()]
    _insert_units(conn, benefit_units + form_units)
    n_fields = sum(len(f["fields"]) for f in forms.values())
    log(f"catalogue: {len(benefits)} benefits, {len(forms)} forms with {n_fields} fields (all references resolved)")

    # --- chunks + vocabulary --------------------------------------------
    all_units = law_units + pdf_units + eko_units + benefit_units + form_units
    chunk_rows = []
    for u in all_units:
        if not u.searchable:
            stats[f"not_searchable:{u.source_type}"] += 1
            continue
        for c in chunk_unit(u):
            chunk_rows.append((c.chunk_id, c.unit_key, c.ordinal, c.start, c.end))
            stats[f"chunks:{u.source_type}:{u.tier or '-'}"] += 1
    conn.executemany("INSERT INTO chunks VALUES (?,?,?,?,?)", chunk_rows)
    vocabulary = build_vocabulary(u.text for u in all_units if u.searchable)
    conn.executemany("INSERT INTO sparse_vocabulary VALUES (?)", [(w,) for w in sorted(vocabulary)])

    build_id = _build_id(data_dir, catalog_dir)
    meta = {
        "build_id": build_id,
        "built_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "parser_version": PARSER_VERSION,
        "eko_as_of": eko_as_of,
        "units": str(len(all_units)),
        "chunks": str(len(chunk_rows)),
        "vocabulary": str(len(vocabulary)),
    }
    conn.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
    conn.commit()
    conn.close()
    tmp.replace(db_path)

    # --- review report: every law with its tier and reason -------------
    var_dir.mkdir(parents=True, exist_ok=True)
    report = var_dir / "law-tiers.tsv"
    with report.open("w", encoding="utf-8") as f:
        f.write("tier\tlaw_id\tunits\tdoc_type\tregion\tinsurers\treason\ttitle\n")
        order = {"core": 0, "context": 1, "specialist": 2}
        for m in sorted(law_meta.values(), key=lambda m: (order[m["tier"]], m["law_id"])):
            f.write(f'{m["tier"]}\t{m["law_id"]}\t{m["unit_count"]}\t{m["doc_type"]}\t{m["region"]}\t'
                    f'{",".join(m["insurers"])}\t{m["tier_reason"]}\t{m["title"]}\n')

    tiers = Counter(m["tier"] for m in law_meta.values())
    tier_units = Counter(u.tier for u in law_units)
    summary = {
        "build_id": build_id,
        "seconds": round(time.time() - started, 1),
        "laws_by_tier": dict(tiers),
        "law_units_by_tier": dict(tier_units),
        "chunks": len(chunk_rows),
        "chunks_by_source": dict(sorted(stats.items())),
        "vocabulary": len(vocabulary),
        "report": str(report),
    }
    return summary
