# SV-Lotse — an honest AI guide through Austrian social insurance

> From a life situation (*"My mother needs help at home"*) to the right benefit, office, form and document —
> with **verbatim, checked quotes** from official sources, an honest **"I don't know"** when the sources are silent,
> and a hard **medical limit**: no diagnoses, no medical advice.

![Short tour: sign-in, sourced answer, memory under user control, companion mode](docs/images/tour.gif)

**Hackathon project** · KI Challenge 2026 of the Austrian social insurance (Vienna, 5–6 November 2026), Use Case 1
"Versicherten-Chatbot". Built in about 30 hours by a team of three students. This repository is a prototype with
synthetic data only — it is not an official service of the social insurance.

[Deutsche Kurzfassung](README.de.md)

---

## Why it matters

Many older people find it hard to navigate benefits such as *Pflegegeld*, rehabilitation or prevention check-ups:
forms are long, responsibilities are split between several insurers, and generic chatbots answer confidently even
when they are wrong. SV-Lotse is designed for people over 50 and the relatives who help them:

- **Verified sources instead of confident guesses.** Every factual statement is backed by a quote that is checked
  *technically* against the source text before it is shown. If no source supports an answer, the assistant says
  *"Das weiß ich nicht."* and points to the next sensible step (which office to ask).
- **A medical limit that holds.** Questions about values, risks, doses or "what do I have?" are answered with a fixed,
  friendly refusal and a referral — never with a diagnosis.
- **Digital inclusion.** Large type, simple language ("Leichte Sprache"), several answer languages, one question at a
  time with quick-reply buttons, and a **companion mode** so that a helper can watch the screen on their own phone and
  point at things with a red laser dot — without being able to click anything.
- **Data under the user's control.** The assistant remembers useful facts across chats (e.g. *"lives in Graz"*), shows
  them, and lets the person delete each one with a cross. Identifiers and illnesses are never stored in that memory.

## Feature tour

| | |
| --- | --- |
| ![Sign-in with fictional example personas](docs/images/01-anmeldung.jpg) | **Demo sign-in.** No real accounts: a name or one of the fictional personas (e.g. *Maria Beispiel, 78, after a hospital stay*). Nothing leaves the browser except the questions. |
| ![Answer with highlighted, verified quotes](docs/images/02-belegte-antwort.jpg) | **Sourced answers.** Quotes are highlighted in the original source text with document and page. "Mehr lesen" opens the surrounding passage. (Screenshot: recorded demo mode, labelled *"Aufgezeichnete Fundstellen, nicht live"*.) |
| ![Memory dialog with a cross next to each entry](docs/images/03-gedaechtnis.jpg) | **Memory under user control.** Facts remembered across chats, an AI summary, change in your own words, delete one entry (×) or everything. If the summary model is unavailable, the entries stay visible. |
| ![QR code and technical details of companion mode](docs/images/04-begleiter-qr-diagnose.jpg) | **Companion mode ("Begleiter").** Explicit consent, then a QR code. The helper scans it and sees a read-only, end-to-end encrypted mirror. "Technische Details" shows which path is used and what is reachable. |
| ![Helper's view: read-only mirror](docs/images/05-begleiter-zuschauer.jpg) | **Helper's view.** The mirror runs in a sandboxed iframe without scripts; the helper can only point. A dot fades out after a moment. |

Not shown in screenshots, but implemented: step plan for a life situation, form preparation inside the chat
(values only from what the person says or confirms, PDF draft marked "review before use", nothing is submitted),
explanation of an uploaded own document in plain words, appointment preparation, an MCP endpoint with 14 tools.

## Architecture

```mermaid
flowchart LR
  subgraph Browser["Browser (React 19 + Vite)"]
    UI[Chat UI<br/>large type, quick replies]
    MEM[Memory dialog<br/>× per entry]
    BEG[Companion mode<br/>rrweb mirror + laser]
  end
  subgraph Backend["Backend (FastAPI, Python)"]
    STREAM["/api/v1/chat/stream (SSE)"]
    SAFE[Medical limit + emergency detection]
    PLAN[Planner: clarify or search]
    CHECK[Quote verification]
    FORM[Form chat → prefill_form]
    MSTORE[(Memory + demo sessions<br/>SQLite)]
    RELAY[Relay: forwards only<br/>encrypted frames]
    MCP["/mcp (14 tools)"]
  end
  subgraph Knowledge["Knowledge library (sv_knowledge)"]
    IDX[(SQLite FTS5 +<br/>embedded Qdrant)]
    PRIV[(Private store:<br/>profile, uploads, drafts, 24 h)]
  end
  LLM[[OpenAI-compatible model<br/>default: Azure gpt-5-4-mini]]
  EMB[[Voyage embeddings<br/>optional]]

  UI -->|cookie + CSRF| STREAM --> SAFE --> PLAN --> IDX
  PLAN --> LLM
  IDX --> CHECK --> LLM
  CHECK -->|"quotes found verbatim, else 'Das weiß ich nicht'"| UI
  STREAM --> FORM --> PRIV
  MEM --> MSTORE
  BEG <-->|WebSocket, E2E encrypted| RELAY
  IDX -.-> EMB
```

**Trust principles, as implemented**

| Principle | How |
| --- | --- |
| Verified quotes | The model must cite passages; the backend checks that each quote occurs verbatim in the retrieved source before showing it. Paraphrases are labelled as such. |
| Honest "I don't know" | No evidence → `nicht_belegt` with *"Das weiß ich nicht"* and a referral, never an invented answer. |
| Medical limit | Rule-based detection before any model call (values, risks, doses, self-diagnosis, stopping medication) → fixed answer + referral; emergencies → emergency numbers first. |
| Memory under user control | Visible list, × per entry, "delete all"; no insurance numbers, IBANs, e-mail, phone numbers; illnesses only on explicit request. |
| Companion mode is read-only | Sandboxed iframe without `allow-scripts`, `pointer-events: none`, only pointer coordinates travel back; the server sees ciphertext only (key in the URL fragment). |
| Minimal data | Synthetic demo sessions (no login), private records expire after 24 h, query log stores only tool name, topic and hit count. |

## Tech stack

Python 3.12–3.14 · FastAPI · LangChain (model adapter) · SQLite FTS5 · Qdrant (embedded) · Voyage embeddings (optional)
· any OpenAI-compatible chat model (default Azure OpenAI `gpt-5-4-mini`) · MCP (Streamable HTTP) ·
React 19 · Vite 8 · rrweb · WebCrypto (AES-GCM) · plain CSS with variables.

## Quick start (Windows, one command)

Requirements: Windows 10/11, [Node.js 22 LTS](https://nodejs.org), Python 3.12–3.14 (if missing, the script uses
[uv](https://docs.astral.sh/uv/) to fetch Python 3.13 for this project only).

```powershell
git clone <this repository> sv-lotse
cd sv-lotse
powershell -ExecutionPolicy Bypass -File scripts\start-lokal.ps1
```

The script installs dependencies (first run only), creates `.env` from `.env.example`, checks the model
(`scripts/selbsttest.py`, never prints the key), starts the backend on `127.0.0.1:8765` and the frontend on
`https://<your-wifi-ip>:5173`, and prints a QR code for a phone in the same Wi-Fi. `Ctrl+C` stops everything.

- **First run:** edit `.env` (see below) and start again.
- **Certificate warning:** the local HTTPS certificate is self-signed. Accept it once ("Advanced → Continue").
  HTTPS is needed so that phones can use WebCrypto for the companion mode.
- **Phone cannot connect?** Allow Node.js for *private networks* in the Windows firewall prompt. Many dormitory and
  hotel Wi-Fis isolate devices from each other (client/AP isolation) — open a phone hotspot, connect the laptop to it
  and restart the script. In the app, *Mitschauen → Technische Details* shows what is reachable.
- **Without any internet / without a model:** open `…/?praesentation=1`, account menu → *Demo-Modus (aufgezeichnet)*.
  This replays recorded search excerpts and is clearly labelled as not live.
- Options: `-NoHttps` (companion mode then works only in a second window on the same device), `-BuildIndex`
  (build the knowledge index from the source data), `-SkipInstall` (faster restart).

Linux/macOS (manual): `python3 -m venv .venv && .venv/bin/pip install -r requirements.lock && .venv/bin/pip install
--no-deps -e ./knowledge -e .`, then `SV_DEMO_ENABLED=true .venv/bin/uvicorn backend.main:app --port 8765` and in
`frontend/`: `npm ci && VITE_HTTPS=1 npx vite --host`.

## Configuration

All settings live in `.env` (template: [`.env.example`](.env.example)); exported variables win. Keys stay on the
server side and are never sent to the browser.

| Variable | Meaning |
| --- | --- |
| `AZURE_API_KEY` | Key of your model endpoint (edit `.env` yourself, never commit it) |
| `AZURE_OPENAI_BASE_URL` | Azure: `https://<resource>.openai.azure.com/openai/v1` · OpenAI: `https://api.openai.com/v1` · other: any OpenAI-compatible base URL |
| `AZURE_OPENAI_MODEL` | Deployment / model name, default `gpt-5-4-mini` |
| `AZURE_API_STYLE` | `auto` (Azure or api.openai.com) or `openai` (any OpenAI-compatible `/chat/completions` with Bearer auth; plain `http` only on localhost, e.g. a local model) |
| `AZURE_MAX_REQUESTS_PER_MINUTE` | Default 60 — one chat turn needs about 8 model calls |
| `AZURE_MAX_CONCURRENT_REQUESTS` | Default 4 |
| `VOYAGE_API_KEY` | Optional semantic search; without it, keyword search only |
| `SV_DATA_DIR`, `SV_DB_PATH`, `QDRANT_PATH` | Source data and index (see *Data sources*) |
| `SV_DEMO_DB` | Memory + demo sessions. On a server use an **absolute** path outside the release directory |

Check the model at any time: `.venv\Scripts\python scripts\selbsttest.py`.

## Tests

```powershell
.venv\Scripts\python -m pytest -q tests knowledge/tests
cd frontend; npm test; npm run build
```

Status on 8 November 2026 (Windows 11, Python 3.13): **1058 passed, 5 skipped** (Python) and **56 passed** (Node);
the production build succeeds. Skipped: the Linux-only server updater test (4) and one test that needs the full
challenge form set. Model calls are mocked in tests; the live model, real phones and the full knowledge base are
verified manually.

## My contribution (Yehor Vorobiov)

I worked on the frontend and the companion mode:

- **Frontend foundation:** Vite + React scaffold, the API adapter that normalises old and new backend responses
  (`src/api/normalisieren.js`), backend status, source cards with highlighted quotes and "Mehr lesen", demo sign-in
  with fictional personas and the recorded demo mode.
- **Conversation UI for people over 50:** early thread/quick-reply prototype, larger and simpler layout, medical-limit
  and "not verified" states, calendar reminder (.ics) — the final chat UI was then built by Samuel on top of it.
- **Letter-to-form prototype** ("Vom Brief zum Antrag"): turning a discharge letter into a pre-filled application
  in the conversation; the production form flow was later implemented in the backend by Markus.
- **Companion mode ("Begleiter-Modus")** — `frontend/src/begleiter/`: consent flow, QR code, read-only rrweb mirror in a
  script-less sandbox, shared fading red laser pointer, plain-language error texts, test bench. Samuel replaced the
  public WebRTC broker with an end-to-end-encrypted relay on our own backend.
- **After the hackathon:** fixes for the presentation issues (form values asked again, empty memory, endless companion
  loading), diagnostics view, one-command local start, model self-check, this README.

## Team and credits

- **Samuel Konrad** — knowledge base and retrieval library (`knowledge/`), chat UI, memory, encrypted relay.
- **Markus Stoeger** (with Codex) — backend, agent and form flows, deployment.
- **Yehor Vorobiov** — frontend foundation, companion mode (see above).

See [CONTRIBUTORS.md](CONTRIBUTORS.md) if present in your copy.

## Data sources and licences

- The challenge source data (laws, benefit catalogues, the medication reimbursement code, forms) was provided by the
  organisers through a protected share. **It is not part of this repository and is not redistributed.** Without it the
  backend starts, reports `knowledge_ready: false` and answers honestly with *"Das weiß ich nicht"*.
- Curated catalogue entries in `knowledge/catalog/` cite their public sources (social insurance websites).
- The sample discharge letter and any real documents are not included. All personas and example values are fictional.
- The social insurance logo in `frontend/src/assets/` was used with permission for the challenge prototype only.
- Code licence: to be agreed by the team (see the publishing checklist).

## Known limitations

- Prototype: no real authentication (demo sessions only), no submission of forms, no production hardening.
- Answer quality depends on the source index; the quote check proves that a quote exists, not that it is the most
  relevant or up to date.
- The full knowledge base requires the challenge data; without it most questions end in "I don't know".
- Companion mode on phones needs HTTPS and devices that can reach each other (no client isolation); tested on one
  machine with two browser tabs, not yet on iOS Safari after the latest changes.
- Rate limits of the model endpoint apply; one turn uses about 8 model calls.

## What we learned

- **Honesty is a feature you have to engineer.** "I don't know" only works if the system checks quotes technically
  and if the UI makes the unverified state visible instead of hiding it.
- **Demos fail at the edges.** All three issues at our presentation (re-asked form values, empty memory, endless
  loading) came from state and infrastructure — a release directory per deploy, a profile nobody wrote, a missing
  timeout — not from the AI. Every connection step now has a timeout and a visible state.
- **Accessibility is more than font size.** One question at a time, buttons instead of typing, plain language and
  letting a trusted person look along helped our test personas more than any single visual change.
- **Small teams need contracts.** A written API contract (`docs/frontend-api.md`) let three people build backend,
  knowledge base and frontend in parallel overnight.
