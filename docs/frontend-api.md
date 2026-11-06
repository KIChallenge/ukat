# Dashboard API contract

5 November 2026. Active repository: **private** `Samuelk0nrad/sv-ki-challenge`.
Backend and frontend release `4c985d0` are publicly deployed, including the
upload/form workspace and approved photo-OCR correction. Public browser acceptance
passed on 5 November. Check runtime availability via `/health`; a branch push or
local verification alone is not a deployment.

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
Without configured authentication, private operations stay disabled. The opt-in
synthetic browser demo described below is an additional REST-only access path.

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
Production nginx has a scoped 16 MiB limit for `/api/v1/documents`; the backend
file limit remains 15 MiB. Larger authenticated uploads still need live acceptance.

If Azure is configured, the Knowledge package also sends document text/images
to Azure for extraction/transcription. Without Azure, text PDFs use rules;
photos/scans are unsupported. Documents are not sent to the embedding provider.
Only synthetic or supplied anonymized challenge examples may be used here.

## Azure answers

`POST /api/v1/frage` with `{ "frage": "Was ist Pflegegeld?", "sprache": "en",
"leichte_sprache": true }`, 2–500 trimmed characters. Optional `sprache` defaults
to `de`; allowed codes: `de`, `en`, `uk`, `tr`, `bs`, `hr`, `sr`, `ar`.
`leichte_sprache` is a strict boolean, default false. Unknown fields/codes are 422.
These additions passed an actual Azure run in the internal server preview;
they are also included in the verified public backend release described below.
The backend calls public Knowledge tools and Azure; the browser never
needs an Azure key. Questions are transmitted to Azure when evidence exists;
the anonymous statistics log does not anonymize that transmission.

Response: `status` (`belegt` / `nicht_belegt`), `antwort`, `quellen`, `aussagen`,
`modell`, `hinweis`, `erklaerung`, `usage`, `modus`, `ablauf`, `abbruch`.
Each source has **`id`, `title`, `excerpt`, `citation`,
`read`**. Migrate the old `quellen[].source.filename/page` rendering to
`citation` and `read`. Claims have `text`, `quellen_id`, `beleg`.

`antwort` and `aussagen` consist of verified original quotations, unchanged
by the requested language. With non-German `sprache` or `leichte_sprache: true`,
`erklaerung` may additionally contain `{text, sprache, leichte_sprache, hinweis}`.
Render it separately with its AI-paraphrase label. It is not a literal quotation
or a semantically verified claim; do not hide the original evidence. If evidence
validation fails, the explanation is discarded. Otherwise `erklaerung` is null.
Simpler wording is requested from the model; certified easy-language compliance
has not been established. A source quote is not
an entitlement decision or a guarantee of clinical relevance. Render text,
source labels and the orientation notice visibly. No evidence yields HTTP 200,
`nicht_belegt`, an honest “Das weiß ich nicht.” and empty sources/claims.

Question validation uses HTTP 422 (`detail`). Azure errors use `detail`:
429 with `Retry-After: 60` (shared budget), 503 (not configured/access denied),
502 (upstream/invalid model output), 504 (timeout). Retrieval errors before
Azure use the tool `error` object above. Support both error shapes. The model
budget is `AZURE_MAX_REQUESTS_PER_MINUTE` (default 10) calls/minute and
`AZURE_MAX_CONCURRENT_REQUESTS` (default 4) concurrent calls per process; default
Azure timeout 30 seconds. Avoid duplicate submission and preserve input.

Under load, waiting calls are served oldest chat turn first. A new turn is only
admitted while the minute budget still covers about 8 calls for every running turn
plus its own; otherwise it gets 429 (`Das gemeinsame KI-Aufruflimit ist erreicht …`,
`Retry-After` until a minute slot frees) at once. A call that cannot get a slot until
3 seconds before the turn budget (`SV_AGENT_TIMEOUT_SECONDS`) ends also gets 429
(`Gerade laufen viele KI-Anfragen gleichzeitig …`, `Retry-After: 5`) instead of a
504 when the budget is over. In the chat stream both arrive as an `error` event with
`code: 429`. Waiting for a slot counts against the turn budget, not the Azure timeout.

`usage`: `{model_calls, measured_calls, prompt_tokens, completion_tokens,
total_tokens, cached_prompt_tokens, cost_usd}`. Counters come from Azure, never
estimates. Missing/invalid measurements stay null. No model call means zero.
Rejected/invalid model answers still count if Azure reports usage. Costs remain
null until actual pricing is provided; Voyage/document processing are excluded.

### Bounded public agent (actual Azure preview verified)

Server flag `SV_AGENT_ENABLED=false` by default: fixed search then answer,
`modus: "suche"`, `ablauf: []`. With the flag enabled, Azure chooses among the
nine public contract tools; private tools remain excluded even with a valid
Bearer token. At most 12 tool attempts (including fallback), 8 planning
rounds and `SV_AGENT_TIMEOUT_SECONDS` (default 50) for the whole question.
In the demo chat the turn budget is split: the agent stops planning once less
than 45 % of it is left (`abbruch: "time_limit"`) and answers with the evidence
found so far; a quote selection that runs past 85 % of the budget yields a
stored `nicht_belegt` answer, an explanation that runs out is dropped (the
verified quotes remain), and the plan revision only starts with 5 s left.
Each planning round is one model call, so long searches also count against
`AZURE_MAX_REQUESTS_PER_MINUTE`.
Planning and final answer share the same model-call budget and usage meter.

`modus: "agent"` identifies the autonomous path; `"rueckfall"` identifies fixed
search after planning supplied no evidence. `ablauf` is a list of
`{tool_name, status, trefferzahl}`; blocked unknown/private names become null,
not arbitrary model output. It contains no arguments, planner prose or source
content. `abbruch` is null or a technical reason such as `tool_limit`,
`round_limit`, `time_limit`, `invalid_plan`, `planner_unavailable`, `no_evidence`.
Only evidence actually returned by validated tools can support final quotes;
no raw tool JSON or free planning text appears in the answer. A partially
completed run is not proof that every possible source was checked.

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
Current counters include controlled preview, smoke and evaluation calls;
they are not counts of real end users. The 14-case retrieval evaluation was
run through the public tool endpoint and therefore adds 14 normal test entries.
`ki_nutzung` adds aggregate technical counters (`antworten`, `modell_aufrufe`,
`erfasste_aufrufe`, the token counters above, `kosten_usd: null`, `hinweis`).
Unknown token measurements keep the respective aggregate null. The answer log
stores only UTC time, configured model, counters and technical answer status;
no question/language/form values or tool contents.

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
Public endpoint examples:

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

**Deployment status, verified 5 November:** the public backend now reports
version `0.2.0`, runtime and knowledge ready. Backend and frontend are on
`4c985d07e04ea068fc08f9c3bc6224922248c059` from private `main` (PR #14), including
the upload/form workspace and photo-OCR correction. Samuel's clarification/quick-reply
feature and source-reader fix were already published in `7209b23`.
That public browser flow was checked from a
life-situation question through clarification and quick reply to a sourced
answer and follow-up suggestions. “Read more” loads actual form sections without
403. Earlier public checks covered REST search, forms, benefits, statistics,
actual Azure answers, MCP inventory/calls and authenticated synthetic PDF drafts;
private prefill without authentication remains 401. The indexed corpus contains
27,584 passages and 14,899 dense vectors.

The served chat uses demo sessions, streaming explanations, source cards,
clarifications and quick replies. Upload/fact inspection and confirmed form/PDF
preparation are now published and passed actual public browser acceptance:
synthetic PNG upload, extracted facts with evidence, explicit identity inputs
and individual date adoption, confirmation, PVA draft creation and verified PDF download. Release
checks passed: 32 Node tests and 311 Python tests, with one data-dependent test
skipped. Full PDF-flow coverage is limited to the PVA Pflegegeld form; all seven
available forms had their metadata checked. Language selection, token counters
and agent trace remain API features without dedicated controls in this UI.

The server is pinned to a tested release; frontend publication is separate from
backend publication, and a branch push alone is not a deployment.

Language, usage and bounded public-tool loop passed actual Azure preview
verification and independent review: search_knowledge followed by
read_law_section, four measured model calls, 10,906 tokens, 7.91 seconds.
An original quote plus separately labelled English explanation was returned.
This one technical run is not a general quality or cost benchmark.
Private Knowledge records (profiles, documents and drafts) retain the separate
24-hour lifetime described below.
`list_sources` should use a small
explicit page (e.g. limit 10); its default 50 entries currently exceed the
8192-byte output budget with the full corpus and return 503.

## No-login demo chat (deployed on the public domain)

Markus replaced personal username/password accounts with a **synthetic demo
without login**. The APIs below are implemented in private `main` and deployed at
`https://svagent.markusstoeger.com` on revision `4c985d0` (5 November 2026).
The public runtime has `SV_DEMO_ENABLED=true`; `/health.demo_enabled` reports
activation. The code default remains disabled (`SV_DEMO_ENABLED=false`).
The local Azure request cap is 30 model calls per minute, approved by Markus.
The deployed chat uses cookie/CSRF sessions and SSE, with browser-local chat
presentation and a separate document/form workspace. No username/password authentication is introduced;
local persona selection does not authenticate a real person.

An anonymous browser session grants access only to that browser's synthetic
profile, uploaded examples, drafts and history. It does **not** authenticate
ChatGPT, grant access to another browser, or identify a real patient. Dashboard
cookies are never accepted as MCP authentication; existing Bearer clients remain
supported independently. If both are supplied on REST, the demo cookie takes
precedence; an expired/invalid cookie is rejected instead of silently falling
back to public hybrid search. Start a new session or clear the demo. Do not put
any shared token in the frontend.

### Start, reload, clear

| Method / path | Request | Response |
| --- | --- | --- |
| POST `/api/v1/demo/session` | JSON `{ "synthetic_only": true }` | `{ "demo": true, "csrf_token": "…", "hinweis": "…" }`; HttpOnly cookie |
| GET `/api/v1/demo/session` | Existing cookie | `{ "demo": true, "csrf_token": "…" }`; rotates CSRF for a reload |
| GET `/api/v1/chat/history` | Existing cookie | `{ "turns": [{ "frage": "…", "antwort": <AnswerResponse> }] }` |
| PUT `/api/v1/demo/chat` | Cookie + CSRF, JSON `{ "chat": "<id>" }` | `{ "chat": "<id>" }`; makes this chat's conversation active (see below) |
| DELETE `/api/v1/demo/chat/{chat}` | Cookie + CSRF | `{ "deleted": true }`; deletes only this chat's history, plan and form progress |
| DELETE `/api/v1/demo/session` | Cookie + CSRF | `{ "deleted": true }`; revokes cookie, clears history and Knowledge private records |

Use same-origin relative API URLs. Cookies are Secure, HttpOnly, SameSite=Strict;
local HTTP requires the explicit server setting `SV_DEMO_COOKIE_SECURE=false`.
Only origins in `SV_CORS_ORIGINS` may mutate a demo session. No client-selected
account or session ID is accepted. All demo POST/DELETE requests, including tool
calls, upload and streaming, must send `X-CSRF-Token` and a browser-provided
`Origin`; **start** needs Origin and acknowledgement, but no previous CSRF.
GETs do not need CSRF. Session/CSRF credentials must not appear in URLs, logs,
recordings or committed fixtures. Keep CSRF in memory; recover it via GET after
reload. Reload in one tab rotates it, so another tab may need to reload on HTTP 403.

**Several chats per session.** The UI keeps several chats per account. Each chat
has its own conversation in the backend: history, step plan and in-chat form
progress. `PUT /api/v1/demo/chat` with the client chat id (1–64 characters
`A–Z a–z 0–9 _ -`) parks the active chat's conversation and restores the
requested one, or starts it empty. Uploaded documents and PDF drafts belong to
the session and are **kept** when a chat is opened, created (“Neuer Chat”) or
deleted. Only DELETE `/api/v1/demo/session` (log-out, “Alle Chats löschen”)
removes them; a different account in the same browser always gets a new session.
At most 10 inactive chats are kept per session (oldest are dropped); during a
running answer both chat endpoints return HTTP 409. The chat id is a label within
the cookie's session, not an account or session id.

History contains up to 30 completed turns per chat and survives a reload in the same
browser. Sessions expire absolutely 30 days after creation; starting an existing
session does not extend it. The last six turns, with a bounded context, go only
to Azure to resolve follow-up questions. History is context, never new evidence
or confirmation of form values. Knowledge uploads/profile/drafts keep their
separate 24-hour TTL. For a new demo choose “Clear demo”, then start again;
show an empty state after clearing. This is browser memory, not cross-device
personal-account memory. Creation is bounded (30/minute, 500 active sessions).

### Stream a chat answer

`POST /api/v1/chat/stream` accepts exactly the `/api/v1/frage` body:

```json
{ "frage": "Und welche Stelle ist dafür zuständig?", "sprache": "de", "leichte_sprache": false }
```

Language in the chat: send `sprache` only when the person chose one. Without
`sprache` the Lotse answers in the language of the message (detected on the
server; a neutral reply like a place name keeps the language of the previous
turn; dialect counts as German). An explicit `sprache` always wins. The chosen
or detected language applies to the explanation, clarification question,
`warum`, `optionen` (including the added "I don't know"), `vorschlaege`, the plan
summaries, direct replies and the fixed safety and route texts (emergency numbers
142/144/1450/141 and 01 406 43 43 are the same in every language). The search
question stays German, and the verified quotes in `antwort`/`aussagen` stay
German originals under a localised intro such as "Original quotes from the
documents (in German):". `result.sprache` names the language of the turn;
`erklaerung.sprache` is `de` if the model answered German anyway. Render answer
text with `dir="auto"` (Arabic is right-to-left). `leichte_sprache: true` asks
for short, simple sentences in the explanation and simple clarifications.

Use `fetch` plus a ReadableStream reader, not browser EventSource (POST + CSRF).
Content-Type is `text/event-stream`; each event has one JSON `data` field. Decode
UTF-8 incrementally and handle arbitrary byte boundaries; do not assume a network
chunk equals one event. Typical ordered events:

```text
event: status
data: {"phase":"suche","text":"Ich suche passende Originalquellen."}

event: status
data: {"phase":"belege","text":"Ich prüfe die Zitate."}

event: sources
data: {"antwort":"In den Unterlagen steht: …","quellen":[],"aussagen":[]}

event: status
data: {"phase":"erklaerung","text":"KI-Erklärung – bitte mit den Originalquellen vergleichen.","hinweis":"…"}

event: explanation_delta
data: {"text":"Die zuständige "}

event: explanation_delta
data: {"text":"Stelle …"}

event: result
data: {"status":"belegt","antwort":"…","quellen":[],"aussagen":[],"erklaerung":{"text":"Die zuständige Stelle …","sprache":"de","leichte_sprache":false,"hinweis":"…"},"usage":{},"modus":"suche","ablauf":[],"abbruch":null,"modell":"gpt-5-4-mini","hinweis":"…"}

event: done
data: {"ok":true}
```

The abbreviated examples demonstrate event shape; real citations/claims/usage
use the full existing AnswerResponse schema. `sources` contains already checked
original quotations. Keep them visible in their own source cards. Append real
Azure `explanation_delta.text` only to a separate **KI-Erklärung** area; it is a
paraphrase, not a verbatim quote. The UI labels it visibly with “KI-Erklärung ·
bitte mit den Quellen vergleichen” above the text, during streaming and in the
final answer; `erklaerung.hinweis` is the tooltip and screen-reader text. Render all text as plain text. Replace provisional
state with the final `result` and use its measured usage. An unanswerable or
medical-limit request can complete without any explanation_delta.

After headers, failures are SSE `error` with `{ "code": 502, "message": "…" }`
and `done` with `{ "ok": false }`. Before streaming, invalid input/session/CSRF
uses normal HTTP 400/401/403; an already active answer in this browser is HTTP 409.
Treat EOF without final `result` and successful `done` as interrupted. On error,
abort, incomplete EOF or timeout, **clear the partial explanation**, keep the
user's input, and show a readable retry action. Such turns are not added to
history. There is no automatic replay or reconnect of a POST.

Use AbortController for “Stop”; leave time for the server's 50-second overall
budget (for example a 65-second client deadline). Retry manually after the first
request has stopped. Usage can be unknown for an interrupted provider stream;
never claim a measured cost or fill missing counters with zero.

```javascript
const start = await fetch('/api/v1/demo/session', {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ synthetic_only: true }),
});
if (!start.ok) throw new Error('Demo konnte nicht gestartet werden.');
const { csrf_token } = await start.json(); // memory only
const controller = new AbortController();
const response = await fetch('/api/v1/chat/stream', {
  method: 'POST', signal: controller.signal,
  headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf_token },
  body: JSON.stringify({ frage: 'Meine Mutter braucht Hilfe. Was kann ich vorbereiten?' }),
});
// Consume response.body with an incremental SSE parser; controller.abort() stops.
```

### Explaining an own document (`status: "dokument"`)

With a signed-in account (`X-SV-Nutzer`), a request such as „Kannst du mir den
Befund erklären?“ or „Ich verstehe den Brief nicht“ is answered from the
person's own uploaded document instead of the knowledge base (attached via
`dokumente`, else the document explained in the last turns, else the newest
upload). Events: `status` with `phase: "dokument_erklaerung"`, then
`explanation_delta` chunks, then `result` with `status: "dokument"`; there is no
`sources` event. The result has `antwort` = `erklaerung.text`, empty
`quellen`/`aussagen`, no `wegweiser` and
`erklaerte_dokumente` = `[{id, datei, art, datum?}]`. The UI labels the text
„KI-Erklärung · bitte mit Ihrem Dokument vergleichen“. The model gets the page
text with name, birth date, SV-Nummer, address and contact data blanked out; it
restates the document only (no rating, prognosis, therapy or medication
advice). A treatment decision („Soll ich laut Befund das Medikament
absetzen?“) keeps the medical limit. An unreadable document gives
`status: "direkt"` with an honest text.

### Clarifications and quick replies (`feat/rueckfragen`)

Before each streamed turn, one bounded **planner** call decides whether the
Lotse asks one targeted clarification first or searches. It replaces the
previous follow-up rewrite: the same call turns the message plus the last six
turns into a standalone question (answers to earlier clarifications included).
The stream starts with `status` phase `verstehen`.

- Clarification turn: event `rueckfrage` with
  `{ "frage": "…", "warum": "…", "optionen": ["…", "…", "Das weiß ich nicht"] }`,
  then `result` with `status: "rueckfrage"`, `antwort` = the question,
  `rueckfrage` = the same object, empty `quellen`/`aussagen`, no `sources`
  and no explanation. The turn is stored in history like any other.
- Show `optionen` as quick-reply buttons on the latest message only; a click
  sends the option text as the next `frage`. Free text stays possible.
- Answer turns carry `vorschlaege`: up to three short follow-up questions for
  quick-reply buttons (empty when the planner failed).
- At most two clarifications in a row; then the server always searches.
  Clarifications never ask for names, contact data, insurance numbers, dates
  of birth, diagnoses, symptoms, findings, medication or therapy (server-side
  filter on top of the instruction). Clear factual questions get no clarification.
- Planner output is navigation only, never evidence or a confirmed form value.
  If the planner fails, the turn continues as a plain search.
- Each clarification becomes one `klaeren` plan step per topic (`rueckfrage-<thema>`,
  e.g. `rueckfrage-bundesland`; `rueckfrage-N` without a topic). Only the newest
  open one is settled by the next message: a quick reply or a short „Das weiß ich
  nicht“ at once, anything else by the planner (`beantwortet` → `done` with the
  answer, `unbekannt` → `skipped`, `themenwechsel` → `skipped` with a neutral
  summary and no recorded answer, `offen` → unchanged). Starting an appointment
  search or a form also leaves the open question behind. A topic the person
  could not answer is never asked again in other words.
- Benefits the person explicitly rules out („…, aber keine medizinische Pflege“)
  are kept for the chat: the planner, the explanation and the plan revision get
  them, they add no plan steps and their open steps become `skipped`.
- `/api/v1/frage` stays stateless and never returns a clarification; its
  response simply includes `rueckfrage: null` and `vorschlaege: []`.

### Step plan (`feat/plan-steps`)

Each demo session has a **step plan** that the UI shows next to the chat. The
catalogue decides which kinds of steps exist and seeds default steps; the
Lotse (model) decides which steps apply, their order, their status and a short
summary. Code: `backend/plan.py`.

- After an answer (`belegt` or `nicht_belegt`, never after a clarification or
  a medical refusal) the server collects the benefits and forms the answer's
  own sources point at (`read.tool` `get_benefit` / `get_form`), loads their
  catalogue entries (public tools, no model) and builds templates:
  `leistung`, `klaeren` (several responsible authorities), `unterlagen`
  (required documents), `antrag` (first form), `erledigen` „Antrag einreichen“
  and a second `erledigen` „Entscheidung abwarten und Erinnerung setzen“
  (id `erinnerung:<benefit_id>`). „Ich habe den Antrag abgeschickt“ finishes
  `antrag` and the submission and sets the waiting step to `in_progress`; it
  sets no reminder.
- Then one bounded model call (`json_schema` `lotse_schritte`) returns the
  whole new plan. It runs only when a plan or a template exists. The server
  checks shape only: known `kind`/`status`, ids from the plan or the templates
  (new steps get `agent-N`), `benefit_id`/`form_id` only from the catalogue,
  bounded text, no health or identity data in titles or summaries, `done`
  needs a summary. Templates are only offered: a benefit's templates enter the
  plan only if the model lists it in `passende_leistungen` (the answer
  recommends it); benefits the answer only compares or rules out add no steps.
  If the call fails, the old plan plus the templates of the first new benefit
  is used (only for a procedural request). A plan problem never fails the turn.
- A new plan starts only for a procedural request (apply, report, submit, by
  message, standalone question or the planner's `anliegen`), never for a
  definition like „Was ist Pflegegeld?“, even when the answer cites a catalogue
  benefit.
- **Cases.** Every step belongs to a case with a stable key, independent of
  the catalogue: the `benefit_id`; else `form:<form_id>` (or the benefit the
  form belongs to); `termin` for the appointment flow; the in-chat form flow;
  or `thema:<slug>` for steps without a catalogue entry (e.g. a Krankengeld plan
  started from the answer). Clarifications are general steps (`case: ""`).
  The stored plan keeps up to 4 cases and the active one (`aktiver_fall` from
  the model, e.g. after „Zurück zum Pflegegeld“; an appointment or form flow
  makes its own case active). Steps of a paused case are never dropped
  silently, and a topic switch never marks a case „nicht nötig“: only a
  message that cancels something („brauche ich nicht mehr“) allows it. The
  appointment steps (incl. the open „Arzttermin vereinbaren“) are always
  stored. The sent plan shows the active case and the general steps in full
  and each paused case as one `leistung` line with id `fall:<case>` and a
  progress summary („Pausiert: 2 von 6 Schritten erledigt. Als Nächstes: …“),
  at most 8 lines; when space is short, paused cases share one line
  `fall:weitere` („Weitere Fälle: Pflegegeld, Arzttermin“) instead of
  disappearing. Every sent step carries its `case` key (additive field; the
  frontend may ignore it).
- „Wo stehe ich?“ / „Was ist noch offen?“ is answered from the plan; „Als
  Nächstes“ names the first open step one can act on, not a benefit heading.
- When the plan changed, the stream sends `plan` after `sources`/explanation
  and **before** `result`. Treat it like `result`: apply it only after `done`
  with `ok: true`.
- `GET /api/v1/chat/plan` returns the current plan (cookie, no CSRF). Clearing
  the demo session deletes it.

```json
{ "version": 3, "steps": [
  { "id": "antrag:pva_pflegegeld", "kind": "antrag", "title": "Antrag: Pflegegeld",
    "status": "in_progress", "summary": "…", "ref": { "benefit_id": "pflegegeld", "form_id": "pva_pflegegeld" },
    "case": "pflegegeld", "source": "catalog", "artifacts": [{ "type": "draft_pdf", "ref": "d_…", "label": "PDF-Entwurf" }] } ] }
```

`kind`: `klaeren | leistung | unterlagen | antrag | erledigen`.
`status`: `open | in_progress | done | skipped`. `source`: `catalog | agent`.
`artifacts` are attached when the plan is sent, from the session's private
store: the newest draft of the step's form (`draft_pdf`, download via
`/api/v1/drafts/{ref}/pdf`) and up to three uploaded documents on `unterlagen`
steps. They are never part of the stored plan or the model input.

Quick actions are **not** part of the contract: the frontend derives them from
`kind`, `status` and `artifacts` (`frontend/src/plan.js`). Every chat action
sends a visible sentence the user could also type.

### Uploads and forms in this demo

The browser cookie plus CSRF replaces the shared Bearer token for **REST only**.
Call the existing endpoints/contracts unchanged:

1. Upload a synthetic PDF/photo via `/api/v1/documents` (multipart; no manual
   Content-Type header) and inspect extraction_status.
2. `extract_document_facts`: show the evidence page/quote, owner and sensitivity.
3. `list_forms` / `get_form`: display the actual available template and its fields.
4. Let the user explicitly enter/confirm fictional values; call `prefill_form`.
   Never label a model guess as `user_stated`, silently save it as confirmed,
   or infer signature/doctor fields from history.
5. Show `filled`, `missing_required`, `needs_confirmation`, `conflicts`, `rejected`
   and `left_for_others`. Mark the result **PDF draft — review before use**.
   GET `/api/v1/drafts/{file_ref}/pdf` uses the browser cookie (no CSRF on GET).
   Fetch the PDF as a blob for preview/download; do not log its contents.

Forms are explicit UI operations. The public chat planner cannot call private
write tools. No signing or submission exists. Session search is intentionally
keyword-only, including cookie-authenticated REST search and `/frage`; Voyage
continues to embed only the normal public, non-session search flow. `/frage`
remains a stateless JSON endpoint; use `/chat/stream` for conversation memory.

### Account documents in the chat (`feat/chat-documents`)

Documents attached with the paperclip in the chat input belong to the signed-in
account (`X-SV-Nutzer`, URL-encoded, like the memory API), not to one chat. They
are kept without expiry (prototype), embedded with Voyage into a separate Qdrant
collection (`sv_user_documents`, every point carries its owner) and only ever
searched for that account. No other account can list, search or reference them.

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/v1/documents/mine` | `{documents:[{document_id, filename, document_type, type_label, issued_at?, issuer?, page_count, extraction_status, uploaded_at, facts}]}` newest first |
| `POST` | `/api/v1/documents/mine` | multipart, exactly one `file` (PDF/JPEG/PNG, ≤ 15 MiB); `Origin` must be an allowed dashboard origin; processes synchronously and returns the entry plus `indexed` |

`POST /api/v1/chat/stream` accepts `dokumente: ["doc_…"]` (≤ 5) for the
attached documents. With an account header the backend then emits a `status`
event with phase `dokumente`, gives the planner the attached documents (and up
to two related ones found by search) with their administrative facts — never
identity values or raw page text — plus a short overview of all uploads, and
lets the explanation mention those hints. A chat session that sends the account
header on private tool calls also sees the account's documents in
`list_documents`/`extract_document_facts`, so form evidence keeps working.

### Forms in the chat (no form window)

"Kannst du mir ein Formular vorbereiten?" (or naming a form) starts a guided flow
in `/chat/stream`, kept per demo session: `rueckfrage` "Welches Formular …?"
(options = available forms) → `rueckfrage` "Mit welchen Angaben …?" (`Aus meinen
Dokumenten` if the account has documents, `Ich schreibe die Angaben hier`) →
answers with status `formular`: Markdown text listing filled and missing fields,
`formular: {form_id, titel, draft_id, file_ref, vollstaendig, ausgefuellt, fehlend, zu_bestaetigen}`
for the PDF download (`GET /api/v1/drafts/{file_ref}/pdf`) and `vorschlaege`
(options of the next choice field, or `Fertig – Entwurf so lassen`). Values the
user writes are mapped onto the open fields and sent to `prefill_form` as
`user_stated`; `abbrechen` ends the flow, a new question leaves it.

A generic request ("den Antrag ausfüllen") takes the form the conversation is
about: the last answers' draft or cited `get_form`/`get_benefit` sources (newest
first), then open `antrag:<form_id>` steps of the step plan; several forms of one
benefit are offered first in the "Welches Formular" options. Values from the
account's documents (identity facts, and fields composed from them) are only
proposed: they are listed for confirmation (`zu_bestaetigen`, quick reply
`Ja, die Angaben stimmen`), do not count as `ausgefuellt` and keep the draft
incomplete until the person confirms or corrects them in the chat.

### Frontend workspace handoff — publicly deployed and accepted

The direct chat request “ja kannst du mir den antrag ausfüllen?” now opens the
same-chat workspace as a frontend navigation action. It does not trigger public
knowledge retrieval or an automatic private write. Information questions and
negations remain in the ordinary chat flow. The form chooser stays visible.

The deployed Knowledge OCR correction requires structured, complete transcription
and rejects provider refusals/empty/unreadable responses instead of treating
them as document pages. The isolated Azure PNG probe and the subsequent fresh
upload in the actual public browser recovered documented identity facts with
page/quote evidence. Old photo uploads previously stored with a refusal
or empty facts need a fresh upload; existing records are not reprocessed automatically.

The published frontend adds “Dokument hochladen” and
“Formular vorbereiten” beside the chat composer. Both open a modal workspace
with document and form tabs in the current chat. An upload can start an empty
chat; that chat and later streamed turns use the same session owner. Changing
chat/account discards transient workspace state. The existing endpoints and
tool contracts above remain unchanged.

- Upload only synthetic/anonymized PDF, JPEG or PNG examples, at most 15 MiB
  and 30 pages. The user must acknowledge the synthetic-demo boundary. Show
  processing, unsupported, failed, empty and truncated extraction states, plus
  each available evidence page/quote. Extraction reports documented facts;
  it does not interpret diagnoses, findings, medication or treatment.
- Discover real forms with `list_forms` and load `get_form` summary plus all
  field pages. Applicant/representative fields are editable when policy permits;
  signatures and physician/institution sections stay read-only. Keep section
  conditions and responsibility visible.
- Identity suggestions use only eligible applicant identity/address fields and
  non-health identity facts. Known other-person assignments are excluded.
  Require applicant-document acknowledgement, then an explicit adoption at each
  field. Competing values remain choices; no value is selected automatically.
  Health-related fields accept only the user's own explicit field entry.
- Validate and display the actual normalized field values before the final
  confirmation. A global checkbox confirms every listed entered value. Any edit,
  adoption or form/representative change invalidates confirmation and the previous
  PDF. Send only reviewed nonempty explicit `field_id` values with
  `origin: "user_stated"` and `use_profile: false`; never send profile/document IDs
  for implicit filling or reuse an old draft's stored values.
- Display `filled`, `missing_required`, `needs_confirmation`, `conflicts`,
  `rejected` and `left_for_others`. An incomplete PDF remains visibly incomplete
  even when downloadable. Fetch the PDF with the current cookie as a verified
  Blob, use a stable draft filename and release replaced/unmounted Blob URLs.
  Nothing is signed, submitted or approved.
- Before opening the workspace, validate the current owner's session even when
  a CSRF token remains in memory. A private-operation HTTP 401 does **not** create
  a replacement session or replay the upload, extraction, draft or download.
  Clear the private panels and ask the user to close and reopen the workspace.
  A stale-CSRF 403 may refresh CSRF once and retry within the same session.
- Cancel work on unmount, ignore stale responses and disable competing actions.
  Private facts, quotes and field values stay outside browser storage, saved
  chat messages, chat-history requests and the public planner. Server-side private
  record retention and optional Azure extraction remain as documented above.

The 32 Node tests cover transport, upload validation, field pagination, value
normalization/policies (including the Reha birth-year field), direct-request
navigation, PDF validation and session renewal boundaries. The combined Python
suite passed 311 tests, with one data-dependent test skipped; PR #14 CI was green.

Public acceptance on exact backend/frontend revision `4c985d0`: the direct request
“ja kannst du mir den antrag ausfüllen?” opened the PVA workspace. Individual
identity suggestions, including the birth date, were adopted; all explicitly
entered values were reviewed and confirmed. The downloaded
Pflegegeld PDF was read with pypdf: `Fam.Name` = `Muster`, `Vorname` = `Erna`,
`Geburtsdatum` = `02.05.1940` from the synthetic example. Six mandatory fields
were deliberately left missing and the interface clearly marked the draft
incomplete. This is a complete tested PDF flow for PVA Pflegegeld, not for all
seven forms. The other templates were checked through actual form metadata.

The deployment guard accepted `4c985d07e04ea068fc08f9c3bc6224922248c059` and exited
successfully after that public flow. The service and update timer are active; the existing parser/index
was retained. Rollback backup:
`/etc/svagent/backups/20261105T213558Z-forms-upload-release`.

## Internal LangChain migration (API-compatible)

The private backend now uses LangChain for model execution, real streamed text,
typed/trimmed conversation messages and StructuredTool calls, plus LangGraph for
the bounded public-tool workflow. Azure and the Knowledge library are unchanged
as providers. No endpoint, request field, SSE event, session identity or source
shape changes for the frontend. Do not expose planner text or raw LangChain event
metadata; consume only the documented SSE/result contract. LangSmith tracing is
explicitly disabled. See `docs/chatbot-architecture.md` for the implementation
boundary and proof. This is repository status, not a live-deployment claim.
