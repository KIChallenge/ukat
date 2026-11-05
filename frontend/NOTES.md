# Frontend notes (hand-over file for people and AI sessions)

Read this first when you continue the frontend in a new session. Keep it current. No secrets in this file (the
repository may become public). Time stamps are Thu 5 Nov 2026, local time.

## 0. Facts ledger (single source of truth; update when a fact changes)
| Topic | Fact (as of 16:55) |
| --- | --- |
| Repos | `origin` = public `KIChallenge/ukat` (FINAL submission only). `private` = closed `Samuelk0nrad/sv-ki-challenge` (daily work, write access confirmed). |
| Branch `frontend/start` | local `19b2d1b` (4 commits ahead of origin); `private/frontend/start` = `88c4634`; `origin/frontend/start` = `4f42715` (old, step 6). The newest local commit(s) are not pushed until a push is approved. |
| Live site | `https://svagent.markusstoeger.com/` serves `frontend/start` revision `3d16bb4` (per `docs/frontend-api.md`; 65 s question timeout, "Mehr lesen" without repeated text), built from private `Samuelk0nrad/sv-ki-challenge`. Pushes are NOT published automatically: Codex deploys the frontend separately. Markus asked for >= 55 s timeout and a loading text without "30 Sekunden": both done (65 s, "bis zu einer Minute"). Statistics include team test calls: never present them as real-user counts. |
| Live endpoints today | New backend is public (`/health` version `0.2.0`, `runtime_ready` and `knowledge_ready` true, checked 5 Nov): `/api/v1/tools/*`, `/api/v1/frage`, `/api/v1/statistik` answer. `/frage` also returns `erklaerung`, `usage`, `modus`, `ablauf`, `abbruch`, and accepts `sprache`, `leichte_sprache`; the UI ignores these so far. |
| Contract | Source of truth is `docs/frontend-api.md` plus `knowledge/contracts/sv-lotse-tools.schema.json` and `.examples.json` on `private/codex/backend-ausbau` (changes often). Always `git fetch private` and read the file; never rely on chat summaries. |
| Plans | `DEMO-PLAN.md` (internal strategy, written before the contract change; where it mentions `/zustaendigkeit`, `/antrag`, `/quellen` or German tool names, the contract wins). DEMO-PLAN section 4 "rows" are the build order from now on; the step numbers 0-6 below are history. |
| UI code vs contract | Migrated (row 6c): `src/api/normalisieren.js` turns new AND old answers into one "Fundstelle" shape; components render only that. New paths are tested only with simulated responses until the endpoints are deployed. |
| Keys | Azure and Voyage keys live only on the server. Never in the frontend, the repo or `VITE_*`. |
| Rules | Address users with "Sie". No model label on recorded answers. Dev text only with `?praesentation=1`. Only ONE session edits this checkout at a time. `DEMO-PLAN.md` never goes into the public repo. |

## 1. Goal
Dashboard for the SV-Lotse (KI Challenge 2026, Use Case 1): find benefits and documents of the Austrian social
insurance, always with sources. Jury criteria that matter for the UI: transparency (sources, limits, "unknown stays
unknown"), usability and understandable language, a convincing 15-minute demo, realistic path to production.
Hard limit of the product: no diagnoses, no interpretation of medical findings, no therapy or medication advice.

## 2. Stack and how to run
Vite 8 + React 19, plain CSS with variables (`src/index.css`), no UI framework. Node >= 20.19 (or >= 22.12).

```
cd frontend
npm ci            # exact versions from package-lock.json (the server does the same)
npm run dev       # http://localhost:5173 (strictPort: fails instead of switching to 5174)
npm run build     # production build into dist/
```
Windows: if `npm` is "not recognized" in a terminal that was opened before Node was installed, restart the app that
hosts the terminal, or call `& 'C:\Program Files\nodejs\npm.cmd' run dev`.

The dev server proxies `/api` and `/health` to `https://svagent.markusstoeger.com` (override with
`VITE_PROXY_TARGET=http://127.0.0.1:8765` in `frontend/.env.local`). Code always calls relative paths (`/api/...`).
Private tool calls need a server-side Bearer token: only through a local proxy header (from `.env.local`), never in the bundle.

## 3. Structure (`src/`)
| File | Purpose |
| --- | --- |
| `main.jsx`, `App.jsx` | Entry; page frame and the font-size switch (A / A+). No login: the example person is fixed (Lena Berger) |
| `api.js` | The only place that talks to the backend (also: search fallback decision, error texts) |
| `api/normalisieren.js` | Pure adapter: `normalisiereSuche/Frage/Lesen/Health/Statistik`, `fehlerAusAntwort`, `speicherId`, `utf8Bytes` |
| `text.js` | Pure helpers: `lesbar`, `teileNachTreffern`, `markiereBelege` |
| `storage.js`, `praesentation.js` | localStorage with try/catch; `?praesentation=1` flag |
| `fall.js`, `FallKontext.jsx` | "Mein Fall": helpers + React context (merken, schritte), storage `sv.fall.v2.<person>` (v1 is converted once on load and then left untouched) |
| `personas.js` | `LENA`, the one fictional example person (id stays `lena` so saved "Mein Fall" data survives) |
| `stream/sse.js`, `stream/chat.js`, `stream/transcode.js` | Incremental SSE parser (arbitrary byte boundaries), answer state (error, EOF, abort clear the partial explanation), /frage -> event transcoding |
| `replay/fixtures.js`, `replay/lotse.js`, `public/fixtures/*.jsonl`, `scripts/fixtures-aufzeichnen.mjs` | Replay layer: recordings wrapped in `new Response(new ReadableStream)`, step table `SCHRITTE`, mode "Aufgezeichnet" (default) / "Live" (key L, presenter only, 8 s timeout then visible fallback). Re-record with `node scripts/fixtures-aufzeichnen.mjs` |
| `route.js`, `components/Routenlinie.jsx`, `components/Icon.jsx` | Route line (Verstehen, Nachfragen, Brief, Wege, Antrag, Erledigen), 10 inline SVG icons |
| `components/` | `Header`, `Dashboard` (two-pane shell: thread 42 % left, Akte 58 % right; at 375 px thread only plus a sticky 44 px strip that opens the Akte full screen), `AskPanel` + `AntwortAnzeige`, `SearchPanel`, `HitCard`, `MehrLesen`, `FallPanel`, `MerkenKnopf`, `BackendStatus` |
| `gespraech/` | The conversation: `verlauf.js` (storage `sv.verlauf.v1`, every message and card validated on load, max 40 turns), `useGespraech.js` (state, free questions: `pruefeGrenze` first, then `/frage` or the stream), `skript.js` (start chips, Rückfragen, route state), `akteKette.js` (search -> benefit -> form chain, no model call), `wege.js` (Weg cards, Beleg objects) |
| `components/` (conversation) | `Gespraech` (log + composer), `Nachricht`, `WegKarte`, `LeistungKarte`, `AkteAnsicht`, `BelegChip`, `Rail` (side sheet), `AngabeTag`. `mock/briefZuAntrag.json` = invented letter for the presenter prototype (the old demo mock is gone) |

## 4. Backend contract (NEW; the UI is migrated, see status row 6c)
- Tools: `POST /api/v1/tools/{name}` (names are English: `search_knowledge`, `read_law_section`, `read_source_page`,
  `list_sources`, `list_benefits`, `get_benefit`, `lookup_medication`, `list_forms`, `get_form`; private: `get_profile`,
  `update_profile`, `list_documents`, `extract_document_facts`, `prefill_form`). `GET /api/v1/tools` lists them with `available`.
  Use `/api/...` (the `/v1/...` alias is not routed in production). No `/zustaendigkeit`, `/antrag`, `/quellen`.
- Search: body `{query, limit}`; `query` max 512 UTF-8 BYTES. Response `results[{source_type, title, content, citation, read{tool,args}, offset, next_offset, content_complete, match}]`, `source_status`.
  "Read more" = call `read.tool` with exactly `read.args`. Never invent file URLs. Zero results with unavailable sources is not proof of absence.
- Answers: `POST /api/v1/frage {frage 2-500}` -> `status belegt|nicht_belegt`, `antwort`, `quellen[{id,title,excerpt,citation,read}]`, `aussagen[{text,quellen_id,beleg}]`, `modell`, `hinweis`. Errors: 422/429(Retry-After 60)/502/503/504 with `detail`.
- Tool errors: `{error:{code,message,retryable}}` (400/401/404/409/413/415/422/500/503/504). Support both error shapes.
- Health: `{status, runtime_ready, knowledge_ready, available_tools, tool_count, version}` (no `indexed_pages`).
- Statistics: `GET /api/v1/statistik` -> `gesamt, ohne_treffer, themen[{thema,anzahl,ohne_treffer}], wissensluecken[{tool_name,thema,anzahl,zuletzt}], letzte_abfragen[{zeitpunkt,tool_name,thema,trefferzahl}]` (no `frage_kurz`).
- Private tools, uploads (`POST /api/v1/documents`, PDF/JPEG/PNG, 15 MiB), drafts (`GET /api/v1/drafts/{ref}/pdf` with Bearer, blob download) need `Authorization: Bearer`; personas and `X-Session-Id` grant nothing.
  Public site: private results only as recorded fixtures. Only synthetic data. nginx has a scoped 16 MiB limit for `/api/v1/documents` (larger uploads not accepted live yet).
- Transition: `POST /api/v1/leistungen/suche` keeps the old `{query, hits, notice}` shape (old PDF-only index). Use as fallback while new endpoints return 404.
- Search can run degraded (keyword only, `degraded: true`): show a neutral notice, keep results.
- Contract vs backend code (seen on `private/codex/backend-ausbau`, 5 Nov): the examples file shows `read.args.offset` = `next_offset`, `tools/search.py` sets it to the START of the shown passage. `MehrLesen` handles both (known start of the text is not appended twice). `content_complete` is false for every window with offset > 0, so "done" means `next_offset === null`. `/frage` runs `search_knowledge` with the question, so a question over 512 bytes is rejected too (checked in the UI).
- `match` is per passage, so a healthy hybrid search can return `keyword`-only or `semantic`-only hits. Decision: the "nur Stichwörter" notice depends only on `source_status.<type>.degraded`, not on `match`.
- Live check 5 Nov: the agent is ON (`modus: agent`). One question used 3 to 5 model calls and the shared limit is 10 per minute, so two quick questions can end in 429 (seen for real). Rehearse with pauses; keep demo mode and the recordings ready. Ukrainian explanations are AI paraphrases and can contain errors (one transliterated "Pflegegeld"); the UI labels them.
- Embeddings: Voyage (public sources only). LLM: Azure `gpt-5-4-mini`. Uploaded documents are processed only by Azure. Embedded Qdrant = one server worker, so expect limited concurrency.

## 5. Conventions
- UI language German ("Sie"); code identifiers and comments mostly German (keep consistent), explanations to the team in English.
- Never `dangerouslySetInnerHTML`. Never secrets in code or in `VITE_*` variables (they end up in the public bundle).
- Colors/radii only via CSS variables in `:root`. Accessibility: labels, `aria-live` for results, visible focus, AA contrast.
- One small commit per step, German `feat:`/`fix:`/`docs:` message, trailer for AI assistance.
- Before every commit: `npm run build`, secret scan (`git grep --cached -i -n -E "api[_-]?key|password|secret"`, plus the first characters of every key you were given; never write key prefixes into this repo), stage only your files.
- Git identity in this repo: GitHub noreply address.

## 6. Status
| Row | Content | State |
| --- | --- | --- |
| steps 0-6 | Setup, Vite+React, status, search, design + demo login, ask mode, "Mein Fall" | done |
| 6b | Truth fixes (DEMO-PLAN rank 1) | done (`90a4fd4`) |
| 6c | Contract migration: adapter for the new shapes with fallback to the old search; health, errors, read-more, degraded notice, statistik normaliser (`getStatistik`, no screen); recorded data and "Mein Fall" storage migrated | done. Tested on the real public backend (dev proxy, 375 px): `search_knowledge`, `read_law_section`, `get_benefit` via "Mehr lesen", real `/frage` with highlighted quotes. Real error bodies checked with curl. Only simulated: 429 countdown, 503/504, `knowledge_ready` false, degraded notice. Old-search fallback was tested before the switch. `getStatistik` only checked as a pure normaliser. |
| rank 2 | Grenze + Nicht-belegt states (client pattern, referral) | done: `src/grenze.js` (diagnosis, therapy, entitlement questions stop in the browser, no request is sent), `GrenzeKarte`, "Nicht belegt" note. Rules are coarse regexes: rehearse the exact jury questions. |
| UI row 2 | SSE parser + replay layer + 13 fixtures (search x2, get_benefit x5, get_form, read_source_page p. 47, /frage with leichte_sprache transcoded, 3 failure cases). Example buttons carry a script step (`satz-alltag`, `satz-spital`, `frage-pflegegeld`); free text stays live. Failure cases: presenter-only buttons under the example questions | done. Not verified against a server with `demo_enabled` (live stream + session code is untested; the public server reports no `demo_enabled`). Live stream fixtures are NOT recorded streams: the /frage one is `transkodiert aus /frage` (real content, timing invented), the failure cases are `synthetisch`. Offline was emulated with a dead API proxy, not by switching Wi-Fi off |
| language | Language select and "Einfache Sprache" live INSIDE the composer (`sprache`, `leichte_sprache`): separate labelled "KI-Erklärung, kein Zitat" block, quotes stay German | done |
| thread + rows 3, 4 | Real conversation thread (log with times, "Heute" divider, status lines from stream status events, structured Lotse messages, chips that become the user's message, composer with language and sample-letter paperclip, history in `sv.verlauf.v1`, "Gespräch löschen" also clears the Akte). Row 3: script chips (`satz-alltag`, `satz-spital`, `frage-pflegegeld`) -> `akteKette` -> up to 3 Rückfragen with "Warum ich das frage" that visibly change the Akte (authority marked "Ihre Angabe", related benefit added), route line fills from the Akte state. Row 4: Weg cards ("Könnte passen, weil" = first sentence of the benefit text, verbatim), Beleg chips open the rail (quote, source, § or page, stand), dashed "Das wissen wir nicht" on EVERY benefit. Old screens "Akte aus einem Satz" and "Frage stellen" are gone | done. Wege shows only script-chosen benefits (1 at first, up to 3 after the answers), not the raw search hits (search ranks "Frühe Hilfen" 2nd for "Alltag"); the other hits sit under "Weitere Suchtreffer (nicht geprüft)". "Mehr lesen" in the rail calls `read_law_section` live (not recorded). Antrag card, letter pane, Erinnerung card are the next session |
| UI direction | Decided: guided conversation (`UI-DIRECTION.md`, committed, internal only). Build order rows there. Row 1 (tokens, icons, two-pane shell, strip, route line, no login) | done. Route stations Wege and Antrag are shown as "(folgt)" (no screen yet), Brief only with ?praesentation=1. SearchPanel is a link at the foot of the Akte, BackendStatus presenter only. Print CSS adapted but not test-printed |
| WOW (decided) | "Brief wird Antrag": fictional letter -> medical text dims -> form fills, every field links to its quote and page; recorded, labelled. Prototype `BriefZuAntrag` + `mock/briefZuAntrag.json` (invented letter and values, REAL field names from `get_form`, only with ?praesentation=1). Show it as "Beispielablauf" unless a real recording of `extract_document_facts`/`prefill_form` (run on the server with the synthetic account, ask Markus) replaces the values. Samuel has backend problems, do not wait for him. Companions: "one sentence -> whole file" (live: list_benefits/get_benefit/list_forms/search) and "jury asks" (live, uses Grenze). Add-on: language switch via `sprache`/`leichte_sprache` (API ready, UI not) | prototype done, real data waiting |
| rank 3 | Replay layer with Samuel's recorded fixtures in the NEW contract shape | waiting for Samuel |
| rank 4-9 | Visual foundation, Lotse path, document step, Antrag preview, Mein Fall auto-filled, presenter mode | planned (see DEMO-PLAN) |
| rank 10-11 | README + submission check, backup video | planned |
| later | Insights view (`/statistik`), simple language + EN, read aloud, calendar (.ics + Google link), upload UI, facility cards from real data | below the cut lines of DEMO-PLAN |

## 7. Open questions / risks
- Push only to `private`, always with an explicit remote (`git push private frontend/start`): the local branch tracks `origin`. Frontend fixes reach the live site only when Codex deploys them.
- `/frage` sources have no completeness flag, so "Mehr lesen" can end in "Kein weiterer Text verfügbar"; the adapter already honours `content_complete` if the backend adds it.
- Before the public submission: check `Beispiel Verbindung API KEY.docx` and the use case docx (contains a password), including git history.
- Organisers: final jury criteria (empty heading in the UC1 document), submission cut-off time, data rights for the sample letter, use of Voyage as external service.
- Agent loop: built by Codex (`SV_AGENT_ENABLED`, off by default; max six public tool attempts; `modus`, `ablauf`; private tools excluded). One agent question can use several of the 10 model calls per minute, so plan for that in the demo.
- Fixtures for rank 3: Samuel records (only fictional or approved anonymised data, label as recorded) real JSON in the NEW shape (search, get_benefit x5, extract_document_facts, prefill_form + PDF, list_forms, list_sources, one not_found error).
- Final merge into public `KIChallenge/ukat`: owner not decided (needs a clean clone test with the README only).

## 8. Repositories and submission
- The organisers require the FINAL results in the assigned public repo `KIChallenge/ukat` (code, config without secrets, docs, README with:
  solution + approach, how to run, dependencies, configuration steps, known limitations) and `KI-Challenge_UseCase.yaml` with `use_case: uc1` in the root.
  Jury Fri 10:00-11:30, final 12:00. Plan the last merge/push early; agree who does it.
- Daily work goes ONLY to `private` (`git push private frontend/start`). `DEMO-PLAN.md`, `UI-DIRECTION.md` and `.local/` never go into the public repo.
- Other teams' public repos (checked 16:00): mostly empty. Re-check later; take ideas, not code.

## 9. Model guidance: Sonnet by default, Opus at checkpoints
Use a NEW session for Opus. Start with "Read frontend/NOTES.md ...", review/ideas only, write decisions into a file here, then implement with Sonnet.
| Checkpoint | When | Model / effort |
| --- | --- | --- |
| A2. UI direction (Messenger + Fall-Akte or guided path), add-ons (maps, calendar, upload) | after 18:00, before visual foundation | Opus, Medium |
| B. Talk track and answers to jury questions | after the path and Antrag screens work | Opus, Medium |
| C. UI review with screenshots | ~23:00 and 07:00 | Opus, Medium |
| D. One hard architecture decision (only if blocked) | on demand | Opus, High, once |
Everything else (migration, components, CSS, tests, commits, README, reports): Sonnet.

## 10. Continuing in a new session (prompt template)
"Read frontend/NOTES.md (section 0 first). Continue with row <X> of section 6. Fetch `private` and read the contract files named in section 0
before touching api code. Explain new concepts briefly (I am a beginner), verify in the browser and with `npm run build`, commit locally,
stage only your files, ask before pushing."
