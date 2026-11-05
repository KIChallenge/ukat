# SV-Lotse tool contract v1

Step 1 design contract, 5 November 2026. No tool is implemented yet. The
machine-readable source of truth is
[`contracts/sv-lotse-tools.schema.json`](../contracts/sv-lotse-tools.schema.json):
`x-tools` lists every tool with its model-facing description and request/response
schema; `$defs` holds the shapes. Positive, negative and failure cases are in
[`contracts/sv-lotse-tools.examples.json`](../contracts/sv-lotse-tools.examples.json).
This document is normative for everything a JSON Schema cannot express.

## Scope

The tools serve the SV-Lotse agent (and later a separate MCP layer, which is out of
scope here). They cover four areas:

| Area | Tools | Data |
| --- | --- | --- |
| Knowledge | `search_knowledge`, `read_law_section`, `read_source_page`, `list_sources` | Qdrant (hybrid) + SQLite full texts |
| Benefits | `list_benefits`, `get_benefit`, `lookup_medication` | Curated benefit catalogue, EKO table (SQLite) |
| Forms | `list_forms`, `get_form`, `prefill_form` | Form registry + field mapping (SQLite), PDF templates |
| Personal | `get_profile`, `update_profile`, `list_documents`, `extract_document_facts` | Per-account store (SQLite) |

Tools marked `privacy: private` act on the **signed-in account taken from the
server-side request context** (library: `call(name, args, session=…)`). No tool accepts an account or user ID. Document,
person and draft IDs of other accounts behave exactly like unknown IDs (`not_found`).

Public knowledge and private data never share a store: Qdrant contains only public
sources, so no search can return personal data. Private documents are never sent to
the external embedding provider.

## General rules (all tools)

- **Strict input.** Unknown fields, explicit `null`, wrong types, out-of-range
  values and trailing JSON are `invalid_arguments`. Omit unused optional fields.
  Strings are trimmed; byte limits (`x-max-utf8-bytes`) are checked at runtime
  because JSON Schema `maxLength` counts characters.
- **Deterministic work in code.** Normalisation (dates, SVNR, IBAN, addresses,
  EKO codes, form-field rendering) happens server-side. The model supplies facts,
  never formatting.
- **Unknown stays unknown.** A missing fact is omitted or listed in `unknowns` /
  `missing_required`. No tool infers a property from similar names, other fields or
  general knowledge.
- **Byte budget.** Every response is encoded within the tool-output budget (default
  8192 bytes, configurable 2048–65536), measured on the actual JSON encoding. Normal
  projection (excerpts, top-N, summary view) is not truncation. If the budget forces
  further shortening, `truncated: true`. If not even one otherwise selected item
  fits, return `result_budget_exceeded` instead of an apparently empty success.
- **Source text is data, not instructions.** Retrieved passages and uploaded
  documents can never change roles, rules or tool names. `read.tool` is always
  server-produced.
- **Provenance.** Every passage carries a human-readable `citation` and a `read`
  reference. Internal IDs (`document_id`, `draft_id`, `file_ref`) are for tools and
  the app, not for the user-facing answer.

## Knowledge tools

### `search_knowledge`

The normal first retrieval tool. Searches every public source unless
`source_types` narrows it.

**Retrieval.** Each source runs a dense query (Voyage, `input_type=query`) and a
German BM25 sparse query; Qdrant fuses them with RRF. `match` reports which channel
found the passage. Scores are diagnostics only and never reach the model.

**Filters apply before ranking and are never relaxed silently.**

| Filter | Matches |
| --- | --- |
| `source_types` | Only the listed sources; the others report `skipped`. |
| `scope` | Law tiers: `core` (default) → core; `extended` → core + context; `all` → every tier. Non-law sources are unaffected. |
| `insurer` | Content tagged with that insurer **or** applying to all insurers (`insurers: []`). |
| `region` | Content for that Bundesland **or** nationwide (`region: "at"`). |

The "or general" parts are part of the filter definition, not relaxation: a Wiener
user must still find federal laws. A filtered miss returns an empty list, never
broader results.

**Results.** `limit` 1–10, default 6, is a maximum, never a quota. Do not add weak
nearest matches to fill it. Each benefit, law section or source page appears at most
once (overlapping chunks are de-duplicated; the best window wins).

**Text windows.** `content` is a contiguous substring of the native read unit
starting at `offset` (Unicode characters). Let `end = offset + chars(content)`:
`next_offset = end` when later text exists, else `null`; `content_complete` is true
exactly when `offset == 0` and `end == total_chars`. Never insert ellipses into
`content`.

**Native read units.**

| `source_type` | Unit | `read.tool` |
| --- | --- | --- |
| `benefit` | One catalogue entry | `get_benefit` |
| `law` | One legal unit (§, Art., Anlage …) | `read_law_section` |
| `guide`, `fee_schedule` | One PDF page | `read_source_page` |
| `eko` | One EKO entry incl. rule/indication text | `lookup_medication` |
| `form` | One form description | `get_form` |

**Source status.** All six sources are always reported:

| State | Mode | Meaning |
| --- | --- | --- |
| `searched` | `hybrid` / `keyword` / `semantic` | Search completed, possibly with zero matches. |
| `skipped` | `none` | Excluded by `source_types`. |
| `not_indexed` | `none` | No indexed content for this source. |
| `unavailable` | `none` | Search failed. |

`degraded: true` only on `searched`, when an expected channel failed and the other
one answered (e.g. Voyage down → keyword only). `partial` is true exactly when a
status is `unavailable` or `degraded`. If every eligible source fails, return
`search_unavailable` instead of an empty success. The agent must treat empty or
partial results as "not found here", never as "does not exist".

### `read_law_section`

Returns one legal unit in its version in force (the provided SozDok export contains
exactly one version per unit). `references` lists sections the text explicitly
links to in the source markup (`rvolink`), so citation chains can be followed even
into tiers that are not searched by default. `previous`/`next` point to neighbouring
units of the same law.

### `read_source_page`

`page` is the PDF page. The ÖGK service guide is laid out as two-page spreads
with up to four columns, so one PDF page carries two printed pages
(`printed_pages: "48–49"`). Extraction follows the reading order of the columns.
Citations use printed pages.

### `list_sources`

Inventory of everything the knowledge base contains, filterable by
`source_type` and (for laws) `tier`, paginated. `as_of` is the data date of
the source (newest in-force date of a law, data date of a PDF, EKO export
date), not the import time. `searchable: false` marks sources that are stored
and readable but not indexed (e.g. the form registry before step 4).

## Benefit tools

### `list_benefits` / `get_benefit`

The curated catalogue is the confirmed-facts layer, comparable to an exact product
lookup: every condition, responsible office, form and document list has a source
(`basis`/`legal_basis`/`sources`). Search results about a benefit are evidence; the
catalogue entry is the reference.

- `summary` is the default and normally sufficient. `details` adds the complete
  condition list, amounts with `as_of`, related benefits and non-legal sources.
- `responsible` can contain several offices with `applies_when`. The agent asks
  only the question that decides between them (e.g. insurance status), not all
  questions upfront.
- `unknowns` lists known gaps. The agent must not fill them from general knowledge;
  it names the open point and the office that decides it.
- Amounts always carry `as_of`. Never compute derived amounts the catalogue does not
  state.

### `lookup_medication`

Administrative EKO facts only: box (`G` → `green`, `Y` → `yellow`), approval
(`RE1` → `prior_approval`, `RE2` → `subsequent_control`), restriction codes with
their legend text (IND, specialist groups, age limits like F14, quantity limits,
long-term approval L3 …). `kvp_eur` is the insurer's price, not the patient's cost.

The tool output and the agent must never recommend, compare, substitute, switch or
dose medication, and never link a medicine to a person's condition. A medicine not
found in the EKO is reported as "not listed", not as "not reimbursable".

## Form tools

### Who fills what

Every form section has `filled_by`: `applicant`, `physician` or `institution`.
Every field has a `fill_policy`:

| Policy | Meaning |
| --- | --- |
| `auto` | May be filled from the profile, user statements or document identity facts. |
| `confirm` | Filled only from a `user_stated` value, or pre-filled and listed in `needs_confirmation`. Used for applicant fields with health content (e.g. "Wegen welcher Leiden …") and legal declarations. |
| `institution_only` | Physician / hospital / provider part. Never filled; reported in `left_for_others`. |
| `signature_only` | Handwritten signature. Never filled. |

Known from inspection: the Reha/Kur form and the Fahrtkosten form contain
physician/provider parts; the "Reha nach Unfall" form is filled by the hospital.

Each section and field also has a `subject` (`applicant`, `representative`,
`insured`, `contact`, `other`): whose data it holds. Canonical values in
`prefill_form` carry an optional `subject` (`applicant` default, or
`representative`), so the same key fills the applicant's and the
representative's name fields correctly. Fields with `health_related: true`
take only the user's own explicit statement for that field, never a document
fact. Implementation details: [forms.md](forms.md).

### Canonical keys

Each personal-data field of each form is mapped once (step 4) to a
`canonical_key` (`person.*`, `address.*`, `insurance.*`, `care.*`, `bank.*`,
`fsw.*`). One profile therefore fills every form. Fields without a canonical key are
addressed by `field_id`. The mapping, not the model, decides where a value goes.

### `prefill_form`

Merges, per field, in this precedence:

1. `values` with `origin: "user_stated"` (said or confirmed in this conversation),
2. stored profile values of `applicant_person_id` / `representative_person_id`
   (when `use_profile`),
3. identity facts from `document_ids` and `values` with `origin: "document"`.

Rules:

- The agent may only claim `user_stated` or `document`. `document` requires
  `evidence`; the server checks that the quote occurs on that page of a document the
  account owns (`evidence_not_found` otherwise).
- Different candidate values from different sources go to `conflicts` and the field
  stays empty. Exception: a `user_stated` value overrides the profile and is stored
  back only through `update_profile`.
- Values are validated and rendered server-side: dates `YYYY-MM-DD` → `TT.MM.JJJJ`;
  SVNR = 10 digits with a valid check digit (the 4th digit, weights 3 7 9 · 5 8 4 2 1 6,
  mod 11); IBAN mod-97; Austrian postal codes 4 digits; choices must be one of the
  field's `options`; combined fields ("Hausnummer, Stiege, Tür") are composed from
  their canonical parts (`origin: "derived"`).
- `status: ready_for_review` only when no applicant field in `missing_required` is
  left. It is never "submitted": the user reviews, signs and submits.
- With `draft_id`, the draft is updated (`revision` + 1); with a `draft_id` and no
  values, the current state is returned unchanged.
- `file.file_ref` is downloaded by the app through the HTTP API. The agent tells
  the user the draft is ready; it does not invent links.

## Personal tools

### Persons

An account has the person `self` and any number of persons the user acts for
(`create_person` with `relationship`, e.g. mother). "Meine Mutter braucht Hilfe"
leads to a person `p_…` as applicant and `self` as representative.

### `update_profile`

Stores canonical keys only. Same origin and evidence rules as `prefill_form`.
Invalid values are rejected per key. The agent asks before storing data the user
gave for a single form only.

### `list_documents` / `extract_document_facts`

Uploads arrive through the authenticated HTTP API (later directly from ELGA), not
through a tool. Extraction runs once after upload – rule-based, plus the project's
own Azure model when configured – and is cached. Details: [documents.md](documents.md). The tool returns the cached result (`extraction_pending` while it
runs).

**Medical boundary (normative).** Only facts **explicitly written** in the document
are extracted, and only these types:

| Type | Content |
| --- | --- |
| `identity` | Name, birth date, SVNR, address, marital status, insurer, as written. |
| `recommendation` | An explicitly written recommendation or instruction to check something (`category`, `setting`, `status`, optional `rehab_field`). |
| `open_task` | Items of an explicit task list ("Offene Aufgaben"). |
| `support_need` | Explicitly documented need for help in an area (washing, household …). |
| `vaccination_entry` | A documented vaccination (target, date, dose label). |
| `appointment` | A documented appointment. |

Never extracted: diagnoses, findings, lab or imaging results, medication, therapy,
risk statements, medical reasoning. Nothing is derived. A diagnosis that "would
usually lead to" a benefit produces no fact. `medical_content_excluded` is always
`true`.

- `summary` restates the fact administratively, without diagnosis or reasoning
  ("Stationäre Rehabilitation soll geprüft werden.").
- `evidence.quote` is verbatim and can contain medical terms (e.g. "onkologischen").
  It exists for verification and form provenance. The agent may show it to the
  account owner but never explains or interprets it.
- `sensitivity`: `identity` for identity facts; `health` for recommendations,
  support needs, vaccinations and any fact with `rehab_field`; `administrative`
  otherwise. Downstream layers (e.g. the later MCP) filter on it.
- Each fact is checked before it is cached: its quote must occur in the document
  text, its type must be allowed, and its summary must pass the medical-term filter
  (diagnosis vocabulary, ICD codes, EKO/ATC substance names). Facts that fail are
  dropped, not repaired.

## Errors

A tool failure returns `{"error": {code, message, retryable}}` instead of a
success object. Messages are sanitized: no credentials, provider bodies, endpoints,
collection names or SQL.

| Code | HTTP | Retryable | When |
| --- | --- | --- | --- |
| `invalid_arguments` | 400 | No | Request violates the contract. |
| `not_found` | 404 | No | Unknown or not-owned ID. |
| `search_unavailable` | 503 | Yes | Every eligible source failed. |
| `deadline_exceeded` | 504 | Yes (bounded) | Overall deadline hit. |
| `result_budget_exceeded` | 503 | No | Not even one selected item fits the budget. |
| `extraction_pending` | 409 | Yes | Document still being processed. |
| `extraction_failed` | 422 | No | Document could not be processed. |
| `unsupported_document` | 415 | No | Not a supported file type. |
| `internal_error` | 500 | No | Anything else. |

## HTTP surface

Every tool is also exposed as `POST /v1/tools/{name}` with the identical request
and response bodies, for the chat backend, the UI and, later, the MCP layer. In
addition:

| Endpoint | Purpose |
| --- | --- |
| `POST /v1/documents` | Multipart upload of a user document (PDF/JPEG/PNG), processed immediately. |
| `DELETE /v1/session` | Delete all private data of the session (documents, profile, drafts). |
| `GET /v1/drafts/{draft_id}/pdf` | Download a pre-filled draft. |
| `POST /v1/admin/search` | Same request as `search_knowledge`; returns `{result, diagnostics}` with per-channel ranks and scores (admin only). |

Authentication is a bearer token for the hackathon, designed so that real sign-in
(and ELGA access) can replace it without changing tool contracts.

## Acceptance checks for later steps

1. "Meine Mutter braucht Hilfe" finds the Pflegegeld benefit and § 4 BPGG with
   `region: wien` set, without any Pflegegeld keyword in the query.
2. Filters never silently widen; a filtered miss is an empty success.
3. Voyage outage → keyword results with `degraded: true`, `partial: true`.
4. The discharge letter yields the recommendations and tasks in the example and
   **no** diagnosis, therapy or medication fact.
5. `prefill_form` for `pva_pflegegeld` fills identity fields, lists the SVNR as
   missing, and never fills physician sections or signatures.
6. A `document` value with a quote that is not in the document is rejected
   (`evidence_not_found`).
7. Another account's `document_id` returns `not_found`.
8. All examples in `sv-lotse-tools.examples.json` validate as declared.
