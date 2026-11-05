"""AcroForm inventory and filling (PyMuPDF).

A *field* is a group of widgets sharing one name (e.g. a Ja/Nein pair or a
value repeated on every page header). Choice options are the widgets'
on-states, labelled with the printed text to the right of each box.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

_GLYPHS = re.compile(r"[-£]")  # Wingdings box glyphs printed next to options


@dataclass
class Option:
    state: str
    label: str
    page: int


@dataclass
class PdfField:
    name: str
    widget_type: str  # text | checkbox | radio | combobox | listbox | signature
    pages: list[int]
    tooltip: str = ""
    max_length: int | None = None
    multiline: bool = False
    options: list[Option] = field(default_factory=list)

    @property
    def is_choice(self) -> bool:
        return len(self.options) > 1

    @property
    def kind(self) -> str:
        if self.widget_type == "signature":
            return "signature"
        if self.widget_type in ("checkbox", "radio"):
            return "choice" if self.is_choice else "checkbox"
        if self.widget_type in ("combobox", "listbox"):
            return "choice"
        return "multiline" if self.multiline else "text"


def _option_label(words, rect) -> str:
    """Printed text right of a box, up to the next box glyph or dotted line."""
    line = sorted((w for w in words if abs((w[1] + w[3]) / 2 - (rect.y0 + rect.y1) / 2) < 5 and rect.x1 - 1 <= w[0] < rect.x1 + 160),
                  key=lambda w: w[0])
    out: list[str] = []
    for w in line:
        text = w[4]
        if _GLYPHS.search(text) or re.match(r"^\.{3,}", text):
            break
        out.append(text.rstrip(":"))
    return re.sub(r"\.{2,}.*$", "", " ".join(out)).strip(" ,:")


def inventory(path: Path) -> list[PdfField]:
    doc = pymupdf.open(path)
    fields: dict[str, PdfField] = {}
    for pno, page in enumerate(doc, start=1):
        words = page.get_text("words")
        for w in page.widgets():
            ftype = w.field_type_string.lower().replace("button", "").replace("box", "box")
            ftype = {"checkbox": "checkbox", "radio": "radio", "text": "text", "combobox": "combobox",
                     "listbox": "listbox", "signature": "signature"}.get(ftype, ftype)
            f = fields.get(w.field_name)
            if f is None:
                f = fields[w.field_name] = PdfField(
                    name=w.field_name, widget_type=ftype, pages=[], tooltip=(w.field_label or "").strip(),
                    max_length=w.text_maxlen or None, multiline=bool(w.field_flags & 4096) if ftype == "text" else False)
            if pno not in f.pages:
                f.pages.append(pno)
            if ftype in ("checkbox", "radio"):
                states = [s for s in (w.button_states() or {}).get("normal", []) if s != "Off"]
                for s in states:
                    if all(o.state != s for o in f.options):
                        f.options.append(Option(state=s, label=_option_label(words, w.rect), page=pno))
            elif ftype in ("combobox", "listbox"):
                for choice in w.choice_values or []:
                    value = choice[0] if isinstance(choice, (list, tuple)) else choice
                    if all(o.state != value for o in f.options):
                        f.options.append(Option(state=value, label=str(value), page=pno))
    return list(fields.values())


def fill(path: Path, values: dict[str, str | bool]) -> bytes:
    """Fill fields by name. Text: string. Choice: the on-state to select.
    Checkbox: True/False. Unlisted fields keep their (empty) default."""
    doc = pymupdf.open(path)
    for page in doc:
        for w in page.widgets():
            if w.field_name not in values:
                continue
            value = values[w.field_name]
            if w.field_type in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
                on = w.on_state()
                selected = value is True or (isinstance(value, str) and value == on)
                w.field_value = on if selected else "Off"
            else:
                w.field_value = str(value)
            w.update()
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def read_values(data: bytes) -> dict[str, str]:
    """Current field values of a filled PDF (for tests and verification)."""
    doc = pymupdf.open(stream=data, filetype="pdf")
    out: dict[str, str] = {}
    for page in doc:
        for w in page.widgets():
            v = w.field_value
            if w.field_type in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
                if v not in (None, "", "Off", False):
                    out[w.field_name] = w.on_state() if v is True else str(v)
            elif v:
                out[w.field_name] = str(v)
    return out
