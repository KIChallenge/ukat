"""Document pipeline: text → candidate facts (rules ∪ optional LLM) → verification → final facts."""

from __future__ import annotations

import logging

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


def _value_in_quote(key: str, value, quote: str) -> bool:
    q = fold(quote.casefold())
    if key == "person.birth_date":
        return str(value)[:4] in quote
    if key == "person.sex":
        return any(t in quote for t in ("(M)", "(W)", "(D)", "männlich", "weiblich", "divers"))
    if key == "person.marital_status":
        return fold(str(value).replace("_", " ")) in q
    return fold(str(value).casefold()) in q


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
            if not category or not verify.category_supported(category, quote):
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
        f["summary"] = verify.summary_for(f) if t != "vaccination_entry" else f["summary"]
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
