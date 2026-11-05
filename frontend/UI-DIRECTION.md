# UI direction (checkpoint A2, Thu 5 Nov 2026, 19:30)

Internal, never public. Checked against `private/main` code and the live backend.

## 1. Recommendation
**Build it as a guided conversation: messenger layout on top, DEMO-PLAN's fixed path underneath.** Not a free chat. The Akte is the hero (58 % of desktop width); chips lead, typing is secondary.

The stream cannot drive a full messenger. It sends 3 fixed status texts, verbatim quotes and one explanation (up to 4000 characters): no chips, cards or file updates, `ablauf` only at the end. The planner cannot touch forms. So short messages, chips and cards come from a client script. Fine, but never call that autonomy.

| Criterion | Guided path | Full messenger | **Guided conversation** |
| --- | --- | --- | --- |
| Autonomy | Weak | Claim would be false | Real agent on free questions; fixed chain said aloud |
| Understandability | Strong | Weak (quotes) | Strong (authored text) |
| Transparency | Strong | Medium | Strong |
| Limits | Strong | Strong | Strongest: plan stays beside the Grenze |
| Innovation | Low | Low | High: the file fills itself |
| "Kein klassischer Chatbot" | Passes | **Fails** | Passes only if the Akte dominates |
| Remaining work | ~6.5 h | Does not fit | 6.75 h, no slack |

Guided is safer. I still pick this: same engine, and it fixes the innovation gap. Keep "no chat bubbles" for the Lotse (plain text); only the user's line is tinted. No typing dots.

**You do not have 11 hours.** With sleep 00:30-05:00 you have **7 net**.

**Contract traps:**
- Once a session cookie exists, every POST, including public tools, needs CSRF (else 403), and search turns keyword-only. Your "good sentences" were tested on hybrid. Start a session only for live chat or upload, never in replay; delete it on reset.
- The server medical filter is 5 phrases and returns plain `nicht_belegt`. Keep `pruefeGrenze` first.
- A stream turn uses several of the 10 model calls per minute: one live question per minute on stage.

## 2. Screen spec
DEMO-PLAN names 5 wow moments and 6 stepper nodes, not "6 moments"; I used its 3-minute beats. Route line: Verstehen, Nachfragen, Brief, Wege, Antrag, Erledigen.
**Desktop:** thread 42 % left, Akte 58 % right. **375 px:** thread only, sticky 44 px strip ("3/6 Brief"); tap opens the Akte full screen.

| Moment | Thread | Akte, desktop | 375 px |
| --- | --- | --- | --- |
| 1 Satz | Input, 3 chips; real status lines from the chain | Grey nodes, "noch unbekannt" | Same |
| 2 Rückfragen | Max 3 chips, "Warum ich das frage". **Ask only what visibly changes the file** | Answers tagged "Ihre Angabe" | Full-width chips, 44 px |
| 3 Brief | Paperclip: card "Beispielbrief, erfunden" | Letter in pane, medical text dims, "Übernommen n / Nicht ausgewertet m" | Letter inline, then collapses |
| 4 Wege | 3-5 cards: "Könnte passen, weil …", Beleg chip | Office, documents, form, dashed "Das wissen wir nicht"; chip opens rail | Cards stack; rail is a bottom sheet |
| 5 Antrag, Erledigen | "4 übernommen, 2 offen, 2 bleiben bei Ihnen", **never 100 %**; reminder card | Fields stagger in; click shows quote; "Entwurf, nicht eingereicht" | Card opens full-screen form |
| 6 Grenze | Violet card, referral | **Nothing changes: that is the point** | Same; strip unchanged |

Recorded blocks carry "Aufgezeichnet"; the prototype keeps "Beispielablauf".

## 3. Components
- **Stay:** adapter (add optional CSRF, `chatStream()`), `grenze.js`, `GrenzeKarte` (in the thread), `AntwortAnzeige`, `MehrLesen`, `MerkenKnopf`, `HitCard`.
- **Akte aus einem Satz:** screen retired, chain promoted to `akteKette.js`. It is your one live moment with no model call.
- **BriefZuAntrag:** content stays, split into letter pane and Antrag card. Map data to the contract buckets (`filled`, `missing_required`, `needs_confirmation`, `conflicts`, `rejected`, `left_for_others`) so a real recording drops in.
- **Mein Fall:** store stays, gains Akte state. `FallPanel` becomes the "Erledigen" view.
- **Demoted:** `SearchPanel` (link in rail), `BackendStatus` (presenter only).
- **Replaced:** `Dashboard` tabs, `AskPanel` (language moves to the composer), `LoginScreen` and persona picker (the contract says no login).

## 4. Build order
| # | Work | h | Until |
| --- | --- | --- | --- |
| 1 | Tokens, icons, two-pane shell, strip, route line, no login | 1.0 | 20:45 |
| 2 | SSE parser, replay, public fixtures | 0.75 | 21:30 |
| 3 | Script state machine, Akte state, `akteKette`; moments 1-2 | 1.25 | 22:45 |
| 4 | Wege and Leistung cards, rail | 0.5 | 23:15 |
| 5 | Letter pane, Antrag card | 0.75 | 00:00 |
| 6 | Grenze in thread, free question, presenter keys | 0.5 | 00:30 |
| | **CUT LINE: tag `demo-stable`, sleep** | | |
| 7 | README, submission check (mandatory) | 0.5 | 05:30 |
| 8 | Mobile and beamer pass | 0.5 | 06:00 |
| 9 | Erledigen view, reminder card | 0.25 | 06:15 |
| 10 | Facility card | 0.5 | 06:45 |
| 11 | Read aloud | 0.25 | 07:00 |

**Gate 22:45:** moments 1-2 run at both widths, or stack the Akte below the thread (same components) and use `/frage` only. **Drop order:** 11, 10, 9. Never 7. Keep the 23:00 Opus review to 15 minutes.

## 5. Add-ons
- **Calendar: IN.** Client-side `.ics` plus Google link. No source holds a real appointment, so call it "Erinnerung", with a date the user picks. Generic title, no name or health text: the link sends it to Google.
- **Upload on the demo session: OUT.** Paperclip attaches the bundled letter only. Backend not live, text may go to Azure, a public URL invites real health data, and the session degrades search. Retry only if `demo_enabled` is true and one full run passes before 05:00.
- **Facility cards: IN, below the cut.** Checked live: source page 47 of 59, **printed S. 92-93**; cite the printed label. It lists 5 centres and offers, **no address or phone**. These are Kur, Reha and Erholung sites you apply for, ÖGK only, not "where to go tomorrow". Offers verbatim, no filtering by condition. The one allowed filter is non-medical: **ANNA for carers (Linzerheim, Tisserand, Hanuschhof)**, offered to Lena herself. Map: one local image, town-level pins, "Ort, nicht Adresse", "© OpenStreetMap-Mitwirkende". No live tiles.
- **Voice: read aloud optional, dictation OUT.** Needs network, audio leaves the browser, venue Wi-Fi decides. Hide the mic.

## 6. Recording stream fixtures
**Format:** `public/fixtures/<id>.jsonl`: metadata line (`quelle`, date), then `{t_ms, chunk}`. Replay wraps it in a `ReadableStream` and `new Response(...)`, so live and replay share **one parser**.

**Tonight, no demo backend needed:**
1. Public tools are live: save `search_knowledge`, `get_benefit` x5, `get_form`, `read_source_page` yourself. Do not wait for Samuel.
2. Call `/api/v1/frage` with `leichte_sprache: true` (otherwise no `erklaerung`), 60 s apart.
3. Convert the JSON: status `suche`, status `belege`, `sources`, status `erklaerung`, `explanation_delta` chunks, `result`, `done`. Content real, timing not: mark `quelle: "transkodiert aus /frage"` and never call it a recorded stream.
4. Add 3 failure fixtures: `error` + `done:false`, EOF without `result`, Grenze with no delta. Partial explanation must clear.

**When `demo_enabled` is true:** a Node script starts a session with `Origin`, keeps cookie and CSRF in memory only, posts the stream, writes each reader chunk with its time. Cap gaps at 1.5 s in replay; if asked, say the wait is shortened.

**Rules:** select fixtures by script step, never by text. Free text in replay gets "Diese Frage ist nicht aufgezeichnet". Replay is the default, `L` goes live, an 8 s timeout falls back and flips the chip visibly. Before commit, `git grep -inE "sv_demo|csrf" frontend/public/fixtures` must be empty. Proof: `npm run build && npm run preview`, Wi-Fi off, all 6 moments, also at 375 px.
