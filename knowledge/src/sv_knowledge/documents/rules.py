"""Rule-based extraction for ELGA documents and discharge letters (no network).

Reads only what is explicitly written:
- identity from label/value lines and ELGA headers,
- recommendations and open tasks from recommendation / notes / task sections,
- support needs from "Pflegebedarf:" statements and "Unterstützung bei …" items,
- vaccination entries from the e-Impfpass.
Sections about diagnoses, findings, course, medication and assessment are skipped.
"""

from __future__ import annotations

import datetime as dt
import re

from ..forms.values import InvalidValue, normalize
from . import verify

MONTHS = {"jän": 1, "jan": 1, "feb": 2, "mär": 3, "mar": 3, "apr": 4, "mai": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12}
_DATE_NUM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
_DATE_TXT = re.compile(r"\b(\d{1,2})\.\s*([A-Za-zÄÖÜäöü]{3})[a-zäöü]*\.?\s+(\d{4})\b")
_HEADING = re.compile(r"^(\d{1,2})(?:\.(\d{1,2}))?\.?\s+([A-ZÄÖÜ].{2,80})$")
# Unnumbered headings ("Empfehlungen:", "WEITERES PROCEDERE", "**Therapieempfehlung(en):**"): recommendation
# headings, and the excluded sections, so that a following "Medikation:" closes the recommendations again.
_PLAIN_HEADING = re.compile(
    r"^[*_#\s]*((?:weiteres |weitere )?(?:procedere|vorgehen)|(?:therapie)?empfehlung(?:en|\(en\))?"
    r"(?: (?:und|&) (?:weiteres )?(?:procedere|vorgehen))?|nachsorge|"
    r"(?:\w+)?(?:diagnosen?|befunde?|medikation|verlauf|anamnese|beurteilung|vorgeschichte|therapie))"
    r"[*_\s]*:?[*_\s]*$", re.I)
_EXCLUDED = re.compile(r"diagnos|vorgeschichte|anlass|verlauf|befund|medikation|beurteilung|patient|anamnese|"
                       r"indikation|zusammenfassung|ergebnis", re.I)
_RECOMMENDING = re.compile(r"empfehl|hinweis|betreuung|pflege|aufgabe|nachsorge|weiter|soziale|procedere|vorgehen", re.I)
_TASK_VERB = re.compile(r"(vereinbaren|koordinieren|abstimmen|organisieren|vorbereiten|prüfen|klären|beantragen|einholen)\s*$", re.I)
_SUPPORT = re.compile(r"unterstützung (bei|beim|im)|hilfe (bei|beim)", re.I)
_BULLET = re.compile(r"^[•▪\-–]\s*$")


def parse_date(text: str) -> str | None:
    m = _DATE_NUM.search(text)
    if m:
        d, mo, y = map(int, m.groups())
    else:
        m = _DATE_TXT.search(text)
        if not m or m.group(2).lower()[:3] not in MONTHS:
            return None
        d, mo, y = int(m.group(1)), MONTHS[m.group(2).lower()[:3]], int(m.group(3))
    try:
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def dates_in(text: str) -> set[str]:
    """Every calendar date written in a text (TT.MM.JJJJ, 4. März 1986, ISO), as YYYY-MM-DD."""
    out: set[str] = set()
    candidates = [(int(m[3]), int(m[2]), int(m[1])) for m in _DATE_NUM.finditer(text)]
    candidates += [(int(m[1]), int(m[2]), int(m[3])) for m in _DATE_ISO.finditer(text)]
    candidates += [(int(m[3]), MONTHS[m[2].lower()[:3]], int(m[1])) for m in _DATE_TXT.finditer(text)
                   if m[2].lower()[:3] in MONTHS]
    for y, mo, d in candidates:
        try:
            out.add(dt.date(y, mo, d).isoformat())
        except ValueError:
            pass
    return out


def document_type(first_text: str) -> str:
    t = first_text[:400].lower()
    if "entlassung" in t:
        return "entlassungsbrief"
    if "impfpass" in t:
        return "impfpass"
    if re.search(r"bildgebend|us-befund|röntgen|sonograph|mrt|ct-befund", t):
        return "befund_bildgebung"
    if "labor" in t:
        return "laborbefund"
    if "arztbrief" in t:
        return "arztbrief"
    return "sonstiges"


def _identity(doc_id: str, pages: list[str]) -> list[dict]:
    facts: list[dict] = []

    def add(key, value, page, quote):
        try:
            value = normalize(key, value)
        except InvalidValue:
            return  # unreadable / invalid value stays unknown
        if not any(f["key"] == key for f in facts):
            facts.append({"type": "identity", "key": key, "value": value, "page": page, "quote": quote})

    for pno, text in enumerate(pages, start=1):
        lines = [ln.strip() for ln in text.split("\n")]
        # label on one line, value on the next (discharge letter tables)
        for i, ln in enumerate(lines[:-1]):
            nxt = lines[i + 1]
            if ln == "Name" and re.fullmatch(r"[A-ZÄÖÜ][\w'-]+( [A-ZÄÖÜ][\w'-]+)+", nxt):
                given, family = nxt.rsplit(" ", 1)
                add("person.given_name", given, pno, f"{ln} {nxt}")
                add("person.family_name", family, pno, f"{ln} {nxt}")
            elif ln == "Geburtsdatum" and parse_date(nxt):
                add("person.birth_date", parse_date(nxt), pno, f"{ln} {nxt}")
            elif ln in ("Wohnadresse", "Adresse") and (m := re.fullmatch(r"(.+?) (\d+\w*(?:/\d+)*), (\d{4}) (.+)", nxt)):
                for key, val in (("address.street", m.group(1)), ("address.house_number", m.group(2)),
                                 ("address.postal_code", m.group(3)), ("address.city", m.group(4))):
                    add(key, val, pno, f"{ln} {nxt}")
            elif ln == "Familienstand" and nxt.lower() in ("ledig", "verheiratet", "verwitwet", "geschieden"):
                add("person.marital_status", nxt.lower(), pno, f"{ln} {nxt}")
        for ln in lines:
            m = re.match(r"Sozialversicherung (.*\b(ÖGK|SVS|BVAEB)\b)", ln)
            if m:
                add("insurance.health_insurer", m.group(2), pno, ln)
        # ELGA header: "Patient: Stefan Testpatient (M) geb. 4. März. 1986 SVNR: 251414022145"
        flat = verify.norm(text)
        m = re.search(r"(?:Patient|Person):\s+((?:[A-ZÄÖÜ][\w'-]+ )*[A-ZÄÖÜ][\w'-]+) \(([MWD])\)\s+geb\. ([^:]+?\d{4})(?: (?:SVNR|Sozialversicherungsnummer): (\d+))?", flat)
        if m:
            quote = m.group(0)
            names = m.group(1).split(" ")
            if len(names) > 1:
                add("person.given_name", " ".join(names[:-1]), pno, quote)
            add("person.family_name", names[-1], pno, quote)
            add("person.sex", {"M": "male", "W": "female", "D": "diverse"}[m.group(2)], pno, quote)
            if parse_date(m.group(3)):
                add("person.birth_date", parse_date(m.group(3)), pno, quote)
            if m.group(4):
                add("person.svnr", m.group(4), pno, quote)
    return facts


def _statements(pages: list[str]):
    """Yield (page, section_title, statement); bullets and wrapped lines are joined and the
    current section carries over page breaks. Short heading-like lines are not statements."""
    section, buf, buf_page = "", [], 1

    def flush():
        joined = verify.norm(" ".join(buf))
        buf.clear()
        parts = [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", joined) if x.strip()]
        # short statements count only if they name a category ("Empfohlen: Anschlussheilverfahren orthopädisch.")
        return [x for x in parts if len(x.split()) >= 4 or (len(x.split()) >= 2 and verify.category_of(x))]

    for pno, text in enumerate(pages, start=1):
        for raw in text.split("\n"):
            ln = raw.strip()
            if not ln:
                continue
            h = _HEADING.match(ln)
            if h and not ln.endswith((".", ",")) and len(ln) < 90:
                for x in flush():
                    yield buf_page, section, x
                section = ln if not h.group(2) else f"{section.split(' » ')[0]} » {ln}"
                continue
            if p := _PLAIN_HEADING.match(ln):
                for x in flush():
                    yield buf_page, section, x
                section = p.group(1)
                continue
            if _BULLET.match(ln):
                for x in flush():
                    yield buf_page, section, x
                continue
            if not buf:
                buf_page = pno
            buf.append(ln)
        # statements never span a page: quotes must be verifiable on one page
        for x in flush():
            yield buf_page, section, x


def _recommendations(pages: list[str]) -> tuple[list[dict], list[dict], list[dict]]:
    recs, supports, tasks = [], [], []
    seen_recs, seen_support = set(), set()
    in_pflegebedarf = False
    for pno, section, stmt in _statements(pages):
        top = section.split(" » ")[0]
        # explicit support needs ("Pflegebedarf: …") count wherever they are documented
        if re.match(r"^[A-ZÄÖÜ][\w ]{2,30}:", stmt):
            in_pflegebedarf = stmt.startswith("Pflegebedarf:")
        if in_pflegebedarf or (_RECOMMENDING.search(top) and not _EXCLUDED.search(top) and _SUPPORT.search(stmt)):
            if _SUPPORT.search(stmt) or in_pflegebedarf:
                for area in verify.areas_of(stmt):
                    if area not in seen_support:
                        seen_support.add(area)
                        supports.append({"type": "support_need", "area": area, "page": pno, "quote": stmt})
        if not top or _EXCLUDED.search(top) or not _RECOMMENDING.search(top) or re.search(r"aufgabe", top, re.I):
            continue
        category = verify.category_of(stmt)
        if not category or category in seen_recs or verify.negated(stmt, category):
            continue
        seen_recs.add(category)
        fact = {"type": "recommendation", "category": category, "status": verify.status_of(stmt),
                "page": pno, "quote": stmt}
        if category in ("rehabilitation", "kur"):
            fact["setting"] = verify.setting_of(stmt)
            field = verify.rehab_field_of(stmt)
            if field:
                fact["rehab_field"] = field
        m = re.search(r"nach Abschluss der [^.,;]+", stmt)
        if m:
            fact["timing_text"] = m.group(0)
        recs.append(fact)
    return recs, supports, _tasks(pages)


_ACTOR = re.compile(r"patient|ärztin|arzt|onkologie|ambulanz|sozialberatung|entlassungsmanagement|dienste|träger|"
                    r"vertrauensperson|unterstützende|angehörige|kostenträger", re.I)


def _tasks(pages: list[str]) -> list[dict]:
    """Rows of an explicit task table ("Offene Aufgaben …"), possibly continued on the next page.
    A row is task text (ending in a task verb, possibly wrapped) followed by its responsibility lines."""
    stream, active = [], False
    for pno, text in enumerate(pages, start=1):
        for raw in text.split("\n"):
            ln = raw.strip()
            if not ln:
                continue
            h = _HEADING.match(ln)
            if h and not ln.endswith((".", ",")):
                if active and not re.search(r"offene aufgaben", ln, re.I):
                    active = False
                if re.search(r"offene aufgaben", ln, re.I):
                    active = True
                continue
            if active and ln not in ("Aufgabe", "Zuständigkeit / nächste Schritte"):
                m = re.match(r"^(.*?\b(?:vereinbaren|koordinieren|abstimmen|organisieren|vorbereiten|prüfen|klären|beantragen|einholen))\s+(.+)$", ln)
                if m and _ACTOR.search(m.group(2)):
                    stream += [(pno, m.group(1)), (pno, m.group(2))]
                else:
                    stream.append((pno, ln))
    rows: list[dict] = []
    pending: list[tuple[int, str]] = []
    for pno, ln in stream:
        if _TASK_VERB.search(ln):
            head = []
            while pending and not _ACTOR.search(pending[-1][1]):
                head.insert(0, pending.pop()[1])
            if rows:
                rows[-1]["responsible_text"] = " ".join(x[1] for x in pending) or None
            task = " ".join([*head, ln])
            rows.append({"type": "open_task", "category": verify.category_of(task), "page": pno, "quote": task})
            pending = []
        else:
            pending.append((pno, ln))
    if rows:
        rows[-1]["responsible_text"] = " ".join(x[1] for x in pending) or None
    return [r for r in rows if r["category"]]  # tasks without an administrative category (e.g. medication) are skipped


def _vaccinations(pages: list[str]) -> list[dict]:
    out = []
    for pno, text in enumerate(pages, start=1):
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        target, dose = None, None
        for i, ln in enumerate(lines):
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            if (not re.search(r"\d{4}", ln) and ":" not in ln and _DATE_TXT.fullmatch(nxt.rstrip("."))
                    and len(ln) < 50 and not ln.startswith(("Dosis", "Auffrischung"))):
                target = ln
            if ln.startswith("Impfdatum:") and target:
                date = parse_date(ln)
                dose = next((x for x in lines[i + 1:i + 4] if re.match(r"(Dosis \d+|Auffrischung)$", x)), None)
                if date:
                    label = f"Impfung gegen {target}" + (f" ({dose})" if dose else "")
                    out.append({"type": "vaccination_entry", "date": date, "summary": label + ".", "page": pno,
                                "quote": ln})
    return out


def extract(doc_id: str, pages: list[str]) -> dict:
    recs, supports, tasks = _recommendations(pages)
    return {
        "document_type": document_type(pages[0] if pages else ""),
        "issued_at": _issued_at(pages),
        "facts": _identity(doc_id, pages) + recs + tasks + supports + _vaccinations(pages),
    }


def _issued_at(pages: list[str]) -> str | None:
    if not pages:
        return None
    first = pages[0]
    m = re.search(r"Entlassungsdatum\s+(\S+)", first)
    if m and parse_date(m.group(1)):
        return parse_date(m.group(1))
    m = re.search(r"\bvom (\d{1,2}\. \w+\.? \d{4})", first)
    return parse_date(m.group(1)) if m else None


def issuer_of(pages: list[str], doc_type: str) -> str | None:
    """Issuing institution: ELGA "Besuch:" line, or the header line of a discharge letter."""
    if not pages:
        return None
    lines = [ln.strip() for ln in pages[0].split("\n") if ln.strip()]
    for i, ln in enumerate(lines[:-1]):
        if ln == "Besuch:":
            return lines[i + 1][:120]
    if doc_type == "entlassungsbrief" and len(lines) > 1 and "frei erfunden" not in lines[1]:
        return lines[1][:120]
    return None
