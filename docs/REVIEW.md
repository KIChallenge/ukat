# Post-hackathon review (8 November 2026)

Scope: everything that changed between 5 Nov 12:00 and 8 Nov (118 non-merge commits: Samuel 57, Markus 34,
Yehor 26, organisers 1), base `origin/main` `41ffe6f` plus the branch `release/portfolio`.
Lines added since 5 Nov 12:00: backend ~9.8k, frontend/src ~8.5k, knowledge ~13.5k, tests ~8.3k, docs ~6.9k.

## Branch base

`release/portfolio` starts from `origin/main` (public `KIChallenge/ukat`, 6 Nov 08:39), not from `private/main`:
the public repo received all final team PRs (#6–#20, incl. the encrypted relay that replaced PeerJS), while
`private/main` stopped at `a8ad0b7` (its content is on `origin/main` as `ef3c7ff`, same patch). Of the two local
commits, `03836c2` (Fragenlauf findings) was cherry-picked; `12920fb` (TURN for PeerJS) is obsolete because PeerJS
was removed. This contradicts the README rule "work only in private"; pushes still go only to `private`.

## Architecture as built

- **Frontend** (React 19, Vite 8): chat UI (Samuel), API adapter and demo modes (Yehor), forms/documents dialogs
  (Markus), companion mode `src/begleiter/` (Yehor; relay transport by Samuel). Demo session via HttpOnly cookie +
  CSRF in memory; SSE streaming; account = browser-local persona id, sent as `X-SV-Nutzer` for memory.
- **Backend** (FastAPI): `/api/v1/chat/stream` → safety rules → planner (LLM, clarify or search) → `sv_knowledge`
  search → quote verification → streamed explanation; form chat → `prefill_form`; memory API; demo store (SQLite);
  `/mcp` with 14 tools; WebSocket relay for companion mode (forwards ciphertext only).
- **Knowledge** (`sv_knowledge`): SQLite FTS5 + embedded Qdrant (one process), Voyage embeddings optional, private
  store (profile, uploads, drafts; 24 h TTL per session).
- **Model**: one OpenAI-compatible chat endpoint behind a process-wide gate (rate per minute + concurrency).

## Findings

Severity: **H** high, **M** medium, **L** low. Status: fixed (commit) / open.

| # | Area | Sev | Finding | Status |
| --- | --- | --- | --- | --- |
| 1 | Correctness | H | Form chat stored stated values only in the current draft; new drafts read the never-written session profile → SVNR etc. asked again per form/chat (presentation issue 1). Test fake shared values across forms, hiding the bug. | fixed `d8a09e1` (+ regression test) |
| 2 | Ops / data | H | Updater extracts each release into a new directory; `SV_DEMO_DB` default is relative → every deploy starts with an empty memory and invalidates sessions (most likely cause of presentation issue 2; server env not verifiable from here). | mitigated `e7e92d6`: startup log + warning, `/health.memory_ready/memory_path_absolute`; **open:** set absolute path on any server |
| 3 | UX / privacy | M | Memory dialog showed only the AI summary; no per-entry delete; summary failure other than HTTPException → 500 → empty dialog. | fixed `e7e92d6` |
| 4 | Privacy (GDPR Art. 9) | M | Planner could store illnesses and identifiers (SVNR, IBAN, e-mail, phone) in long-term memory; health filter only after the family question. | fixed `e7e92d6` (filter in store; illnesses only on explicit user request) |
| 5 | UX | H | Viewer waited forever for the first mirror image ("Das Bild wird geladen …"); no diagnostics. | fixed `b34bdcc`: 20 s limit, readable error, retry, diagnostics |
| 6 | Correctness (LAN) | H | WebCrypto needs a secure context → phones on `http://<LAN-IP>` could never join; QR pointed at `localhost` when opened locally. | fixed `b34bdcc` / `743a142`: optional local HTTPS, script opens LAN URL |
| 7 | Correctness (local) | H | `SV_DEMO_COOKIE_SECURE=true` + plain http → cookie dropped → new session every turn (no history, no profile, no memory context). CORS list lacked the LAN origin → 403 on all writes from phones. | fixed `743a142` (start script sets both) |
| 8 | Ops | M | Vite proxy defaulted to the hackathon server; project unusable once it is shut down. | fixed `b34bdcc` (default `127.0.0.1:8765`) |
| 9 | Rate limits | M | Default 10 model calls/min with ~8 calls per turn → second question waits up to a minute. | fixed `743a142` (60/min default, documented) |
| 10 | Config | M | Only Azure hosts and `api.openai.com` accepted; no other OpenAI-compatible endpoint. | fixed `743a142` (`AZURE_API_STYLE=openai`, http only on localhost) |
| 11 | Portability | M | Python 3.15 (only version on the dev laptop) has no `onnxruntime` wheel → install fails. | handled in start script (uv + Python 3.13) |
| 12 | Flaky tests | L | 4 tests read UTF-8 JSON with the locale encoding (fail on cp1251/cp1252 Windows); 4 deployment tests need Linux bash. | fixed `f017a55` (encoding; skip on Windows) |
| 13 | Security | M | `docs/frontend-api.md`, `docs/betrieb.md` name the hackathon Azure resource, server host and paths. Not secrets, but internal. | clean copy replaces/excludes them |
| 14 | Secrets | H | `Use Case 1 Versicherten-Chatbot V2.docx` (added by the organisers, also in the public repo) contains an SV-Box share link **with its password**. | open — excluded from clean copy; organisers should rotate |
| 15 | Privacy | L | `knowledge/pyproject.toml` contains a teammate's personal e-mail (author field); commit metadata contains personal addresses. | open — clean copy has no history; ask Samuel about the pyproject field |
| 16 | Security | L | Memory identifies users by a client-chosen header (`X-SV-Nutzer` = persona/name). Anyone who knows a name can read that memory. Acceptable for a synthetic demo only. | open (documented limitation) |
| 17 | UX 50+ | L | Diagnostics and error texts are German "Sie"; some technical details (WebSocket) remain inside the collapsible panel only. | ok |
| 18 | Performance | L | Main JS chunk 512 kB (rrweb 261 kB separately); Vite warns. | open |
| 19 | Dead code | L | `Weiche.jsx`/`Pruefstand.jsx` test bench, legacy `/api/v1/leistungen/suche` adapter, `12920fb` TURN branch. | open (harmless) |
| 20 | Ops | L | `start-lokal.ps1` initial version broke on German typographic quotes in PowerShell 5.1 strings. | fixed before commit |

### Secret and personal-data scan

Whole history (`git log --all -p`) and working tree scanned for key formats (OpenAI/Voyage/GitHub/AWS, private keys,
`*_API_KEY=`/token assignments, CSRF/cookie values, e-mail addresses). **No API keys, tokens, cookies or CSRF values
found**; only synthetic test values (`synthetic-test-key`, `'existing'` CSRF stubs) and commit hashes. Findings: #14
(share password in organiser docx), #15 (personal e-mails in author metadata and one pyproject), internal hostnames
(#13). Personas and fixtures are fictional (`example.at` addresses). History was **not** rewritten.

## Test and build results (8 Nov, Windows 11, Python 3.13.18, Node 26)

- Python: `pytest tests knowledge/tests` **1058 passed, 5 skipped** (4 Linux-only updater tests, 1 needs the full form set).
- Node: `npm test` 56/56 passed; `npm run build` succeeds (chunk-size warning only).
- Manually verified in a browser (one machine): login, recorded demo answer, memory list + × delete (DB checked),
  companion QR + diagnostics + read-only mirror in a second tab over the local relay, start script on PowerShell 5.1
  (LAN IP detection, QR in terminal, backend + Vite up).
- **Not verified:** real phones, iOS Safari, a dormitory Wi-Fi with client isolation, a real model key (no key on
  this machine; self-check tested against a local fake endpoint, a DNS failure and a 401), the full knowledge index
  (needs the challenge data), the production server.

## Remaining recommendations

1. Server: set `SV_DEMO_DB` (and all `.local` paths) to absolute paths under `/var/lib/svagent`.
2. Replace `X-SV-Nutzer` with a server-side account bound to the demo cookie before any real users.
3. Ask the organisers to rotate the SV-Box share password.
4. Code-split the main chunk (lazy-load companion mode and markdown).
