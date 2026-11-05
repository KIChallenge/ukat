"""Optional Azure OpenAI extraction (same configuration names as the backend:
AZURE_API_KEY, AZURE_OPENAI_BASE_URL, AZURE_OPENAI_MODEL).

The model only proposes facts with page and verbatim quote; everything it
returns is verified in documents/extract.py and its free text is discarded.
Documents never go to any other provider.
"""

from __future__ import annotations

import base64
import json
import os

import httpx

from . import verify

CATEGORIES = [c for c, _ in verify.CATEGORY_PATTERNS] + ["sonstiges"]
AREAS = [a for a, _ in verify.SUPPORT_AREAS]

SYSTEM = """Du extrahierst aus einem medizinischen Dokument (ELGA-Befund, Entlassungsbrief) ausschließlich
administrative Fakten, die im Text AUSDRÜCKLICH stehen. Du stellst keine Diagnosen, interpretierst keine Befunde,
leitest nichts ab und bewertest keine Risiken.

Erlaubte Fakten:
- identity: Name, Geburtsdatum, SV-Nummer, Adresse, Familienstand, Krankenkasse – genau wie geschrieben.
- recommendation: eine ausdrücklich geschriebene Empfehlung oder Prüfaufforderung (z. B. "Rehabilitation empfohlen",
  "Pflegegeld soll geprüft werden"). Nicht: Therapie, Medikation, Kontrollen von Laborwerten.
- open_task: Einträge einer ausdrücklichen Aufgabenliste.
- support_need: ausdrücklich dokumentierter Unterstützungsbedarf im Alltag (Körperpflege, Haushalt …).
- vaccination_entry: eine eingetragene Impfung mit Datum.

Verboten: Diagnosen, Befunde, Messwerte, Medikamente, Therapien, Begründungen. Im Zweifel weglassen.
Jeder Fakt braucht die Seitennummer und ein WÖRTLICHES Zitat (max. 300 Zeichen) aus genau dieser Seite."""

SCHEMA = {
    "name": "document_facts",
    "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False, "required": ["facts"],
        "properties": {"facts": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["type", "page", "quote", "category", "area", "key", "value", "date"],
            "properties": {
                "type": {"type": "string", "enum": ["identity", "recommendation", "open_task", "support_need", "vaccination_entry"]},
                "page": {"type": "integer"},
                "quote": {"type": "string"},
                "category": {"type": ["string", "null"], "enum": [*CATEGORIES, None]},
                "area": {"type": ["string", "null"], "enum": [*AREAS, None]},
                "key": {"type": ["string", "null"], "enum": ["person.family_name", "person.given_name", "person.birth_date",
                                                              "person.svnr", "person.sex", "address.street", "address.house_number",
                                                              "address.postal_code", "address.city", "person.marital_status",
                                                              "insurance.health_insurer", None]},
                "value": {"type": ["string", "null"]},
                "date": {"type": ["string", "null"], "description": "YYYY-MM-DD for vaccination entries"},
            }}}},
    },
}


class AzureExtractor:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 60.0):
        self.model = model
        self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout,
                                   headers={"Authorization": f"Bearer {api_key}", "api-key": api_key})

    @classmethod
    def from_env(cls) -> AzureExtractor | None:
        key, url = os.environ.get("AZURE_API_KEY"), os.environ.get("AZURE_OPENAI_BASE_URL")
        if not key or not url:
            return None
        return cls(key, url, os.environ.get("AZURE_OPENAI_MODEL", "gpt-5-4-mini"))

    def _chat(self, messages: list[dict], response_format: dict | None = None, max_tokens: int = 4000) -> str:
        body = {"model": self.model, "messages": messages, "max_completion_tokens": max_tokens}
        if response_format:
            body["response_format"] = response_format
        r = self.client.post("/chat/completions", json=body)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""

    def extract(self, pages: list[str]) -> list[dict]:
        text = "\n\n".join(f"=== Seite {i} ===\n{p}" for i, p in enumerate(pages, start=1))
        content = self._chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": text[:60000]}],
                             {"type": "json_schema", "json_schema": SCHEMA})
        facts = json.loads(content).get("facts", [])
        return [{k: v for k, v in f.items() if v is not None} | {"source": "llm"} for f in facts]

    def transcribe(self, data: bytes, mime: str) -> str:
        """Verbatim transcription of a photographed document (one page)."""
        url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
        return self._chat([{"role": "user", "content": [
            {"type": "text", "text": "Gib den gesamten Text dieses Dokuments wörtlich und vollständig wieder, Zeile für Zeile. "
                                     "Nichts ergänzen, nichts zusammenfassen, nichts korrigieren."},
            {"type": "image_url", "image_url": {"url": url}}]}], max_tokens=6000)
