# Profile and documents (step 5)

Private tools from the [contract](tool-contracts.md): `get_profile`,
`update_profile`, `list_documents`, `extract_document_facts`, plus the upload
endpoint and the profile/document integration in `prefill_form`
([forms.md](forms.md)).

## Persons and profile

A session has the person `self` and any number of persons the user acts for
(`update_profile` with `create_person`, e.g. `{"relationship": "mother"}`).
Values use the canonical keys of the shared data model and are validated like
form values (SVNR check digit, IBAN, dates …).

- `origin: "user_stated"` – the user said it.
- `origin: "document"` – requires `evidence` (`document_id`, `page`, `quote`).
  The quote must occur on that page of one of the session's own documents and
  state exactly this value (same date, same sex, whole words); otherwise
  `evidence_not_found`. The same check applies to document values in
  `prefill_form`.

Dates are accepted as `YYYY-MM-DD` or `TT.MM.JJJJ`; they must exist, and birth
dates must not lie in the future.

## Documents

Upload (HTTP, not a model tool): `POST /v1/documents`, multipart `file`
(PDF, JPEG, PNG, ≤ 15 MB, ≤ 30 pages), optional `person_id`. The document is
processed immediately; `list_documents` shows type, date, issuer and status.

Pipeline (`documents/`):

1. **Text**: PDF text layer (PyMuPDF). Photos and scanned PDFs need the Azure
   model for a verbatim transcription; without it they are `unsupported`.
2. **Candidates**: the rule-based extractor (`rules.py`, no network) and, if
   `AZURE_API_KEY` / `AZURE_OPENAI_BASE_URL` / `AZURE_OPENAI_MODEL` are set,
   the Azure model (`llm.py`, structured output). Documents never go to the
   embedding provider.
3. **Verification** (`verify.py`, `extract.py`) – a candidate becomes a fact
   only if
   - its quote occurs verbatim (whitespace-normalised) on the stated page,
   - its category / support area keyword occurs **in the quote itself**,
   - identity values are valid and stated **exactly** in the quote: the same
     calendar date (all dates in the quote are parsed – TT.MM.JJJJ, "4. März 1986",
     ISO), the matching sex marker ("(W)"/"weiblich" only proves `female`), and
     whole words/numbers for everything else ("Wien" ≠ "Wiener"),
   - copied free text (timing, responsibility) passes the medical filter
     (diagnosis vocabulary, ICD codes, ATC substance names); timing such as
     "nach Abschluss der geplanten Strahlentherapie" is generalised to
     "nach Abschluss der laufenden Behandlung" or dropped.
4. **Summaries are fixed templates** per category ("Stationäre Rehabilitation
   soll geprüft werden."); no text from the document or the model becomes a
   summary.

The rule-based extractor reads recommendations only from recommendation /
notes / task sections and skips sections about diagnoses, findings, course,
medication and assessment entirely. Support needs come from explicit
"Pflegebedarf:" statements and "Unterstützung bei …" items.

### Result on the provided documents

| Document | Facts | Content |
| --- | --- | --- |
| Entlassungsbefund (Anna Berger) | 32 | 9 identity; 10 recommendations (stationäre onkologische Reha, Pflegegeld, mobile Pflege, Rezeptgebührenbefreiung, Fahrten, Krankentransport, Fachambulanz-Termine, Behandlungstermine, Ernährungsberatung, Sturzgefahr); 7 open tasks with responsibility; 6 support needs |
| Impfpass | 11 | identity (no valid SVNR), 8 vaccination entries |
| Bildgebende Befunde (US, Röntgen ×2) | 4 each | identity only – findings and treatment decisions ("auf eine Infiltration verzichtet") are not facts |

No diagnosis, finding, therapy or medication appears in any summary. Quotes are
verbatim and may contain medical terms (e.g. "onkologischen"); they serve
verification and must not be explained.

`extract_document_facts` orders facts recommendation → task → support →
identity → vaccination and shortens quotes in the response to ≤ 160 characters
(a prefix of a verbatim quote is still verbatim and still verifies). If the
byte budget is exceeded, `truncated: true`; request `fact_types` (e.g.
`["identity"]`) for the rest. `prefill_form` reads identity facts from
`document_ids` server-side, so they need not pass through the conversation.

## Prefill with profile and documents

Per person and key, `prefill_form` collects candidates and resolves them:

| Candidates | Result |
| --- | --- |
| user statement (this conversation) | wins |
| profile only / document only | used, origin `profile` / `document` |
| profile and document agree | used (origin `profile`) |
| profile and document disagree | **conflict**: field left empty, both candidates in `conflicts`, status `incomplete` |

Health-related fields never take profile or document values (`not_applicable`).

## Privacy

Everything above lives in `var/private.sqlite` (`SV_PRIVATE_DB`), scoped to
the session, expiring after 24 h, never in the knowledge DB or the index.
`DELETE /v1/session` removes all of a session's documents, persons, profile
values and drafts immediately. `X-Session-Id` is a development stand-in for
real sign-in.

Each fact carries `sensitivity` (`identity`, `administrative`, `health`) so a
downstream layer (e.g. the later MCP) can filter: open tasks are
`administrative`; recommendations, support needs, vaccinations and anything
with `rehab_field` are `health`.
