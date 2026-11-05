# Dashboard API contract

5 November 2026. Active repository: **private** `Samuelk0nrad/sv-ki-challenge`.
Backend changes are on `codex/backend-ausbau`; availability on the live server
must be checked via `/health`. Local verification is not a live deployment.

## Canonical tool endpoints

`POST /api/v1/tools/{name}` accepts exactly the request object defined in
`knowledge/contracts/sv-lotse-tools.schema.json` and returns the corresponding
response object. The same names, descriptions, arguments and results are
available through MCP at `/mcp`. `GET /api/v1/tools` lists `name`, `description`,
`privacy`, `available`. All 14 names are registered, including planned tools;
`available: false` means the installed library cannot execute that tool yet.

| Public tools | Private tools |
| --- | --- |
| `search_knowledge`, `read_law_section`, `read_source_page`, `list_sources` | `get_profile`, `update_profile` |
| `list_benefits`, `get_benefit`, `lookup_medication` | `list_documents`, `extract_document_facts` |
| `list_forms`, `get_form` | `prefill_form` |

Use `/api/...` in the dashboard. `/v1/tools/...` is a local compatibility alias
and is **not** routed to the API by the current production nginx configuration.
There are no German MCP tool names or `/zustaendigkeit` / `/antrag` endpoints.

```javascript
const response = await fetch(`${apiBase}/api/v1/tools/search_knowledge`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ query: "Pflegegeld", limit: 5 }),
});
const body = await response.json();
if (!response.ok) throw new Error(body.error?.message ?? "Search failed");
```

Search results are in `results`, with `title`, `content`, `citation` and
`read: { tool, args }`, plus contract-specific metadata. Render `content` and
`citation` as plain text. For “Read more”, call the named reader with its exact
arguments. Do not turn a citation into an invented file URL. Source-page
numbers may differ from printed page labels. `source_status` distinguishes
searched, missing-index and unavailable source types; zero results with
unavailable sources is not proof that the answer is absent from the corpus.

The JSON contract defines byte limits, strict integers, filters, pagination
and supported IDs. `search_knowledge.query` is limited to **512 UTF-8 bytes**,
not 512 characters. Use the published `next`/offset values for reader windows.

Errors have `{ "error": { "code", "message", "retryable" } }`:

| HTTP | Meaning |
| --- | --- |
| 400 | Arguments violate the contract / invalid multipart input |
| 401 | Private operation requires a verified server-side account |
| 404 | Unknown record or tool not implemented by the installed library |
| 409 | Document extraction pending |
| 413 / 415 | Upload too large / unsupported type |
| 422 | Document extraction failed |
| 500 | Sanitized internal failure |
| 503 | Search unavailable or output exceeds budget |
| 504 | Tool deadline exceeded |

Keep the input, show a readable error, and offer retry only when appropriate.
Private bodies and validation errors never echo invalid submitted values.

## Private forms, profiles and documents

Private tool calls, uploads, downloads and deletion require
`Authorization: Bearer <token>`. The current prototype maps one server-side
secret to one **synthetic test account**. This is not multi-user authentication.
Dashboard personas and `X-Session-Id` do not grant access. Do not embed the
shared token in a public JS bundle or store real personal/health information.
Without configured authentication, private operations stay disabled.

- Upload: `POST /api/v1/documents`, multipart `file` (PDF/JPEG/PNG, up to
  15 MiB and 30 pages), optional `person_id`. Returns a document entry and
  `facts` count. Processing runs immediately; `extraction_status` can be
  `ready`, `unsupported`, or `failed`. Check status before extracting facts.
- Extract: `POST /api/v1/tools/extract_document_facts` with `document_id` and
  optional `fact_types`, as defined in the contract. Display each fact's
  evidence page/quote and sensitivity; the extraction is not a diagnosis.
- Prefill: `POST /api/v1/tools/prefill_form` with the contract request.
  Render missing fields, rejected inputs and conflicts. An incomplete draft
  must remain visibly incomplete; never represent a generated file as submitted.
- Download: authenticated `GET /api/v1/drafts/{file_ref}/pdf` (also accepts
  the owned `draft_id`), `application/pdf`, fixed filename `form-draft.pdf`,
  `Cache-Control: no-store`. Fetch as a blob with Authorization, then offer a
  download. A bare link cannot send the Bearer header.
- Delete: `DELETE /api/v1/session` deletes the account's private profile,
  documents and drafts; response `{ "deleted": <record count> }`.

Private records are separate from the public search index and expire after
24 hours on access. The current implementation **persists** drafts/documents;
it is not a stateless anonymous demo. Private HTTP responses use `no-store`.
Production nginx still has a 64 KiB limit; the upload location needs a scoped
16 MiB limit before larger uploads can be used live.

If Azure is configured, the Knowledge package also sends document text/images
to Azure for extraction/transcription. Without Azure, text PDFs use rules;
photos/scans are unsupported. Documents are not sent to the embedding provider.
Only synthetic or supplied anonymized challenge examples may be used here.

## Azure answers

`POST /api/v1/frage` with `{ "frage": "Was ist Pflegegeld?" }`, 2–500 trimmed
characters. The backend calls `search_knowledge` and Azure; the browser never
needs an Azure key. Questions are transmitted to Azure when evidence exists;
the anonymous statistics log does not anonymize that transmission.

Response: `status` (`belegt` / `nicht_belegt`), `antwort`, `quellen`, `aussagen`,
`modell`, `hinweis`. Each source has **`id`, `title`, `excerpt`, `citation`,
`read`**. Migrate the old `quellen[].source.filename/page` rendering to
`citation` and `read`. Claims have `text`, `quellen_id`, `beleg`.

The response consists of verified original quotations. A source quote is not
an entitlement decision or a guarantee of clinical relevance. Render text,
source labels and the orientation notice visibly. No evidence yields HTTP 200,
`nicht_belegt`, an honest “Das weiß ich nicht.” and empty sources/claims.

Question validation uses HTTP 422 (`detail`). Azure errors use `detail`:
429 with `Retry-After: 60` (shared budget), 503 (not configured/access denied),
502 (upstream/invalid model output), 504 (timeout). Retrieval errors before
Azure use the tool `error` object above. Support both error shapes. The model
budget is 10 calls/minute per process, at most two concurrent calls; default
Azure timeout 30 seconds. Avoid duplicate submission and preserve input.

## Anonymous dashboard statistics

`GET /api/v1/statistik` returns:

```json
{
  "gesamt": 3,
  "ohne_treffer": 1,
  "themen": [{"thema":"pflege","anzahl":3,"ohne_treffer":1}],
  "wissensluecken": [{"tool_name":"search_knowledge","thema":"pflege","anzahl":1,"zuletzt":"2026-11-05T15:00:00+00:00"}],
  "letzte_abfragen": [{"zeitpunkt":"2026-11-05T15:00:00+00:00","tool_name":"search_knowledge","thema":"pflege","trefferzahl":0}],
  "quelle": "Lokales anonymes Werkzeugprotokoll.",
  "hinweis": "Only tool name, fixed topic, result count and UTC timestamp."
}
```

No `frage_kurz`, question text, tool arguments, form values, account IDs,
document IDs or tokens are stored. Unknown topics are `sonstiges`.
`gesamt` counts successful tool calls; zero-hit knowledge gaps count only
successful `search_knowledge` calls. Technical failures do not count as gaps.
Azure's internal search counts once; evaluations do not record queries.
Recent calls: at most 50, newest first. Empty data: zero counters/empty lists.
Render UTC timestamps in local time. Statistics do not collect private content.

## Transition and health

`POST /api/v1/leistungen/suche` temporarily preserves the old `{ query, hits,
notice }` shape for the existing dashboard. It searches the **old PDF-only
SQLite database** (`SV_KNOWLEDGE_DB`), not the new laws/EKO/benefits index.
This deliberately avoids invented PDF filenames/hashes for non-PDF sources.
The notice labels the limited corpus. It is not a new German MCP tool and is
not included in the new tool statistics. Migrate to `search_knowledge` for the
complete knowledge corpus.

`GET /health` returns `status`, `runtime_ready`, `knowledge_ready`,
`available_tools`, `tool_count`, `version`. HTTP 200 alone does not establish
knowledge readiness. Show a “knowledge unavailable” state when readiness is
false. The old `indexed_pages` field is not part of the new health contract.

Local API: `http://127.0.0.1:8765`, interactive schema `/docs`.
Default CORS: localhost/127.0.0.1 port 5173. Production frontend and API share
`https://svagent.markusstoeger.com`; configure extra origins server-side.


## Model endpoints and server configuration (Samuel)

These are upstream services used by Python on the server or demo laptop.
The browser calls the SV-Lotse backend and does not receive provider keys.

| Service | Endpoint / configuration | Model |
| --- | --- | --- |
| Azure OpenAI | Base URL `https://aif-dvsv-dev-hackathon-01-we-01.services.ai.azure.com/openai/v1`; chat requests use `POST /chat/completions` below that base | Deployment `gpt-5-4-mini` |
| Voyage | `POST https://api.voyageai.com/v1/embeddings` | `voyage-4-large`, 1024 dimensions |

Azure account name: `aif-dvsv-dev-hackathon-01-we-01`.
Configure `AZURE_API_KEY`, `AZURE_OPENAI_BASE_URL`, `AZURE_OPENAI_MODEL`
and `VOYAGE_API_KEY`, `VOYAGE_MODEL`, `VOYAGE_DIMENSION` server-side.
Actual keys are never included in this document or a public frontend bundle.
See the root `.env.example` for all configuration names.

The agreed implementation uses Voyage embeddings and a keyword-search
fallback; a second Azure embedding model is not planned. Semantic search
also transmits the search query to Voyage. Public source indexing excludes
uploaded user documents. Optional document extraction/transcription uses
Azure; private documents do not go into the public vector index.
Use only synthetic/anonymized challenge examples in the prototype.

Production backend base: `https://svagent.markusstoeger.com`.
For example, after the new deployment:

```text
POST https://svagent.markusstoeger.com/api/v1/tools/search_knowledge
POST https://svagent.markusstoeger.com/api/v1/tools/get_benefit
POST https://svagent.markusstoeger.com/api/v1/tools/list_forms
POST https://svagent.markusstoeger.com/api/v1/tools/list_sources
POST https://svagent.markusstoeger.com/api/v1/frage
GET  https://svagent.markusstoeger.com/api/v1/statistik
GET  https://svagent.markusstoeger.com/health
MCP  https://svagent.markusstoeger.com/mcp
```

**Deployment status, last checked 5 November:** the live backend still
reports version `0.1.0` and 61 legacy PDF pages. The new tool inventory and
statistics endpoints return 404. Full source download has completed;
the new Knowledge build/index and deployment verification are in progress.
Do not interpret the paths above as confirmation that they are live.

Frontend currently served: private `Samuelk0nrad/sv-ki-challenge`, branch
`frontend/start`, explicitly built revision `4f42715`. Frontend publication
is separate from the backend deployment; pushes are not yet an automatic
frontend release. The backend branch is `codex/backend-ausbau`.

Approved follow-up work, **not yet part of the implemented request schema**:
optional `sprache` and `leichte_sprache` on `/api/v1/frage`, technical token
usage measurement, and subsequently a bounded loop with at most six public
tool calls. Private public-demo flows remain recorded until separate session
handling and end-to-end validation are available.
