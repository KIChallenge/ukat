# Frontend notes (hand-over file for people and AI sessions)

Read this first when you continue the frontend in a new session. Keep it current: update the status table and
"Open questions" whenever something changes. No secrets in this file (the repository is public).

## Goal
Dashboard for the SV-Lotse (KI Challenge 2026, Use Case 1): find benefits and documents of the Austrian social
insurance, always with sources. Jury criteria that matter for the UI: transparency (sources, limits, "unknown stays
unknown"), usability and understandable language, a convincing 15-minute demo, realistic path to production.
Hard limit of the product: no diagnoses, no interpretation of medical findings, no therapy or medication advice.

## Stack and how to run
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
The server builds `frontend/` automatically (`npm ci && npm run build`) and serves `dist/` on the same domain.

## Structure (`src/`)
| File | Purpose |
| --- | --- |
| `main.jsx`, `App.jsx` | Entry; owns "who is logged in" and the font-size switch |
| `api.js` | The only place that talks to the backend (`anfrage`, `getHealth`, `sucheLeistungen`, `beschreibeFehler`) |
| `text.js` | Pure helpers: `lesbar` (joins PDF hyphenation, maps symbol-font checkboxes to a box), `teileNachTreffern` (highlighting) |
| `storage.js` | localStorage with try/catch (must work without storage) |
| `fall.js`, `FallKontext.jsx` | "Mein Fall": pure helpers (load/validate/save, `ausTreffer`) + React context with actions (merken, schritte) |
| `personas.js` | Demo personas (fictional; hero = Lena Berger) + guest; example searches that return hits |
| `components/` | `Header`, `LoginScreen`, `Dashboard` (switch Frage/Suche), `AskPanel` + `AntwortAnzeige` (ask mode), `SearchPanel`, `HitCard`, `FallPanel`, `MerkenKnopf`, `BackendStatus` |
| `mock/` | Demo mode: `frageDaten.json` = REAL search excerpts recorded on 05.11.2026 (not live AI answers); the UI always labels them as demo |

## Backend contract (source of truth: `docs/frontend-api.md` on the backend branches)
- `GET /health` -> `{status, knowledge_ready, indexed_pages, version}`
- `POST /api/v1/leistungen/suche` `{query (2-500), limit (1-10)}` -> `{query, hits[{title, excerpt, source{document_id, filename, sha256, page}}], notice}`
- Added on `codex/backend-ausbau` (check the current doc, may change): `POST /api/v1/frage` `{frage}` ->
  `{status: belegt|nicht_belegt, antwort, quellen[{id: Q1...}], aussagen[], modell, hinweis}`, errors 422/429(Retry-After)/502/503/504;
  `POST /api/v1/zustaendigkeit`, `POST /api/v1/antrag`, `GET /api/v1/quellen`, `GET /api/v1/statistik`.
- Rules from the contract: render all text as plain text, never invent download links, always show the notice,
  show loading state, block double submit, offer retry, empty list = friendly message.

## Conventions
- UI language German; code identifiers and comments mostly German (keep consistent), explanations to the team in English.
- Never `dangerouslySetInnerHTML`. Never secrets in code or in `VITE_*` variables (they end up in the public bundle).
- Colors/radii only via CSS variables in `:root`. Accessibility: labels, `aria-live` for results, visible focus, AA contrast.
- One small commit per step, message style `feat: ...` (German), trailer for AI assistance if used.
- Before every commit: `npm run build`, secret scan (`git grep --cached -i -E "api[_-]?key|password|secret"`).
- Git identity in this repo: GitHub noreply address (keeps the private e-mail out of public history).

## Status
| Step | Content | State |
| --- | --- | --- |
| 0-4 | Setup, Vite+React, backend status, search with sources, design + demo login | done (4 local commits) |
| push | `git push -u origin frontend/start`, then pull request | blocked: GitHub login |
| 5 | Ask mode (`/frage`): verified quotes, source cards, "nicht belegt", 429/503/504 | done in the UI; `/frage` is not on the server yet (404), so the demo mode with recorded answers is used until it is deployed |
| 6 | "Mein Fall": saved sources per persona, checklist, print | done (browser-only storage `sv.fall.v1.<person>`, validated on load) |
| 6b | Truth fixes (DEMO-PLAN rank 1): no model label on recordings, persona Lena Berger, "Sie", dev text only with `?praesentation=1` (`src/praesentation.js`), checksum only as tooltip | done |
| 7 | Guided flow with `/zustaendigkeit` + `/antrag` | planned |
| 8 | Insights view: `/statistik` (topics, knowledge gaps), `/quellen` | planned |
| 9 | Forms and documents (stateless prefill, depends on knowledge tools) | planned |
| 10 | Demo polish: replay mode (recorded answers), mobile + beamer check | planned |
| 11 | Freeze 07:00, backup video 08:00, rehearsal 09:00, jury 10:00 (Fri 6 Nov) | planned |

## Open questions / risks
- Push: stored GitHub credential was rejected (401). Re-login needed; if 403, ask Markus to add the account as collaborator.
- Azure: the first key returned 401. A new key for `-we-01` (model `gpt-5-4-mini`) was tested at 15:50 and works. It belongs only on the server (`AZURE_API_KEY`), never in the frontend or the repo.
- `/api/v1/frage` exists on branch `codex/backend-ausbau` but is not deployed (404 on the live server).
- Server Node version must satisfy Vite 8; a failing server build silently keeps the old site online. Add a CI build step.
- Tool names: Samuel's English contract vs Markus's German tools. REST paths `/api/v1/*` should stay stable for the frontend.
- Personas are browser-only. Real login (ID Austria / OIDC) is a roadmap item, not part of the demo.
- Demo safety net: recorded-answer replay mode so the demo survives network or Azure failures.

## Continuing in a new session (prompt template)
"Read frontend/NOTES.md and frontend/src. Continue with step <N> of the status table. Explain new concepts briefly (I am a
beginner), verify each step in the browser and with `npm run build`, commit locally, ask before pushing."

## Repositories and submission (important)
- `origin` = public team repo `KIChallenge/ukat` (everyone can read it). `private` = closed mirror `Samuelk0nrad/sv-ki-challenge`
  (the team works there for now; branch `frontend/start` already exists there).
- The organisers require the FINAL results in the assigned public repo `KIChallenge/ukat` (code, config without secrets, docs, README with:
  solution + approach, how to run, dependencies, configuration steps, known limitations) and `KI-Challenge_UseCase.yaml` with `use_case: uc1` in the root.
  Plan the last merge/push into `KIChallenge/ukat` well before the end (jury Fri 10:00-11:30, final 12:00). Agree who does it.
- Push rule (from 05.11. ~16:30): daily work goes ONLY to `private` (`git push private frontend/start`; write access confirmed). `origin` (public) only for the final submission.
- `frontend/DEMO-PLAN.md` is internal (weak spots, tactics). Do NOT include it in the final merge into the public `KIChallenge/ukat`.
- Only ONE session may edit files in this checkout at a time.
- Other teams' public repos (checked 05.11. ~16:00): most are still empty; only a few have real work. Re-check at 20:00 and Fri 08:00, take ideas, not code.

## Model guidance: Sonnet by default, Opus at checkpoints
Use a NEW session for Opus (switching inside a long session re-reads the whole context at full price). Start it with
"Read frontend/NOTES.md ...", ask for review/ideas only, write the decisions back here, then implement with Sonnet.
| Checkpoint | When | Model / effort |
| --- | --- | --- |
| A. Demo storyline + visual concept + screen list | before building step 7 | Opus, Medium |
| B. Talk track and answers to jury questions (15 min expert jury, 5 min final) | after step 9 | Opus, Medium |
| C. UI review with screenshots (what looks weak for a jury?) | ~22:00 and 07:00 | Opus, Medium |
| D. One hard architecture/trade-off decision (only if blocked) | on demand | Opus, High, once |
Everything else (components, CSS, tests, commits, README, reports): Sonnet.

## Ambition roadmap (value per hour; see status table for done steps)
Guided flow "Lotse-Pfad" (situation -> responsible office -> forms -> documents -> next steps) / Insights view for the
Dachverband (statistics, knowledge gaps, source inventory) / form prefill preview with missing-fields dialogue /
document upload with highlighted explicit recommendations (mock until backend) / personalisation: UI languages,
simple-language mode, voice in/out / presenter mode (guided tour, replay, reset, QR code to the live URL) / final README.