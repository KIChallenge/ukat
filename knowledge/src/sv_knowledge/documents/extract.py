"""Document pipeline: text → candidate facts (rules ∪ optional LLM) → verification → final facts."""

from __future__ import annotations

import logging
import re

import pymupdf

from ..forms.values import InvalidValue, normalize
from ..sparse import fold
from . import rules, verify

log = logging.getLogger("sv_knowledge.documents")

MAX_PAGES = 30
SUPPORTED = {"application/pdf": "pdf", "image/jpeg": "image", "image/png": "image"}


class UnsupportedDocument(ValueError):
    pass


def page_texts(data: bytes, mime: str, llm=None) -> list[str]:
    kind = SUPPORTED.get(mime)
    if kind == "pdf":
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception as e:  # noqa: BLE001
            raise UnsupportedDocument("not a readable PDF") from e
        if doc.page_count > MAX_PAGES:
            raise UnsupportedDocument(f"more than {MAX_PAGES} pages")
        pages = [p.get_text("text") for p in doc]
        if not any(p.strip() for p in pages):
            if llm is None:
                raise UnsupportedDocument("scanned PDF without a text layer; text recognition needs the Azure model")
            pages = [llm.transcribe(p.get_pixmap(dpi=150).tobytes("png"), "image/png") for p in doc]
        return pages
    if kind == "image":
        if llm is None:
            raise UnsupportedDocument("photos need the Azure model for text recognition (AZURE_API_KEY)")
        return [llm.transcribe(data, mime)]
    raise UnsupportedDocument(f"unsupported file type {mime}")


_SEX_MARKERS = {"male": r"\(M\)|\bmännlich\b", "female": r"\(W\)|\bweiblich\b", "diverse": r"\(D\)|\bdivers\b"}
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def value_in_quote(key: str | None, value, quote: str) -> bool:
    """Exact check that a quote states this value (not just something similar):
    dates must be the same calendar date, sex its own marker, everything else a whole word/phrase."""
    if value is None or value == "":
        return False
    text = str(value)
    if key in ("person.birth_date", "person.marital_status_since") or (key is None and _ISO.match(text)):
        return text in rules.dates_in(quote)
    if key == "person.sex":
        return bool(text in _SEX_MARKERS and re.search(_SEX_MARKERS[text], quote))
    if key == "person.svnr":
        digits = re.sub(r"(?<=\d)[\s/]+(?=\d)", "", quote)
        return bool(re.search(rf"(?<!\d){re.escape(text)}(?!\d)", digits))
    if key == "person.marital_status":
        text = text.replace("_", " ")
    needle, hay = fold(text.casefold()), fold(quote.casefold())
    return bool(re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", hay))


_value_in_quote = value_in_quote  # backwards-compatible name


def finalize(document_id: str, pages: list[str], candidates: list[dict], medical: verify.MedicalFilter) -> list[dict]:
    facts, seen = [], set()
    for c in candidates:
        page, quote = c.get("page"), c.get("quote") or ""
        if not isinstance(page, int) or not 1 <= page <= len(pages) or not verify.quote_on_page(quote, pages[page - 1]):
            continue
        t = c.get("type")
        f: dict = {"type": t}
        if t == "identity":
            try:
                value = normalize(c["key"], c["value"])
            except (InvalidValue, KeyError):
                continue
            if not _value_in_quote(c["key"], value, quote):
                continue
            f.update(key=c["key"], value=value)
            dedupe = (t, c["key"])
        elif t in ("recommendation", "open_task"):
            category = c.get("category")
            if not category or not verify.category_supported(category, quote) or verify.negated(quote, category):
                continue
            f.update(category=category, status=verify.status_of(quote))
            if t == "recommendation" and category in ("rehabilitation", "kur"):
                f["setting"] = verify.setting_of(quote)
                field = verify.rehab_field_of(quote)
                if field:
                    f["rehab_field"] = field
            timing = verify.generalize_timing(c.get("timing_text"), medical)
            if timing:
                f["timing_text"] = timing
            if c.get("responsible_text") and medical.clean(c["responsible_text"]):
                f["responsible_text"] = c["responsible_text"][:120]
            dedupe = (t, category)
        elif t == "support_need":
            area = c.get("area")
            if area not in verify.areas_of(quote):
                continue
            f["area"] = area
            dedupe = (t, area)
        elif t == "vaccination_entry":
            date = c.get("date") or rules.parse_date(quote)
            if not date or not rules.parse_date(quote):
                continue
            f.update(date=date, summary=c["summary"] if c.get("source") != "llm" and c.get("summary") else "Eingetragene Impfung.")
            dedupe = (t, date, f["summary"])
        else:
            continue
        if dedupe in seen:
            continue
        seen.add(dedupe)
        f["summary"] = verify.summary_for(f, quote) if t != "vaccination_entry" else f["summary"]
        f["sensitivity"] = ("identity" if t == "identity" else "administrative" if t == "open_task" and "rehab_field" not in f
                            else "health")
        f["evidence"] = {"document_id": document_id, "page": page, "quote": verify.norm(quote)[:400]}
        facts.append(f)
    for i, f in enumerate(facts, start=1):
        f["fact_id"] = f"f{i}"
    return facts


def process(document_id: str, data: bytes, mime: str, medical: verify.MedicalFilter, llm=None) -> dict:
    pages = page_texts(data, mime, llm)
    base = rules.extract(document_id, pages)
    candidates = list(base["facts"])
    extractor = "rules"
    if llm is not None:
        try:
            candidates += llm.extract(pages)
            extractor = "rules+llm"
        except Exception:  # noqa: BLE001 – the rule-based result stands on its own
            log.exception("LLM extraction failed; using rule-based facts only")
    issuer = rules.issuer_of(pages, base["document_type"])
    return {
        "pages": pages,
        "document_type": base["document_type"],
        "issued_at": base["issued_at"],
        "issuer": issuer[:120] if issuer else None,
        "facts": finalize(document_id, pages, candidates, medical),
        "extractor": extractor,
    }
