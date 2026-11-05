# SV-Lotse: Demo plan (written Thu 5 Nov 2026, ~17:00)

Decision document. Sonnet sessions: read this after `NOTES.md`, then implement one row of section 4 at a time.

**One-sentence pitch:** *Aus einem Satz und einem Entlassungsbrief wird in drei Minuten ein belegter Plan mit zuständiger
Stelle, Unterlagen und vorausgefülltem Antragsentwurf, und bei Medizin stoppt der Lotse.*

## 0. Honest status: what I found

| # | Weak spot (seen in the running app or the repo) | Why it hurts | Fix |
| --- | --- | --- | --- |
| 1 | The app is a **search portal with a form**. Tabs: Frage / Quellen / Mein Fall. | The task says literally "kein klassischer Chatbot"; a jury sees exactly that kind of tool. | Guided path becomes the main screen; search moves to a secondary link. |
| 2 | The task's own sentence „Meine Mutter braucht jetzt Hilfe, was muss ich denn da machen?" returns **"Das weiß ich nicht"** in demo mode (tested). Mock keywords only cover Rehabilitationsgeld, Kur/Reha and Vorsorge. | The hero scenario fails on its first sentence. | New hero data (section 4, row 3). |
| 3 | Verified quotes are safe but **unreadable**: "Wie beantrage ich eine Kur?" returns scrambled form-field fragments ("antragsrelevant (Beginn, Arbeitsunfall … Größe Gewicht RR"). | Fails understandability, even though it passes trust. | Main text comes from the curated benefit catalogue (plain German, every statement has a `basis`). Quotes become the proof behind it, not the answer. |
| 4 | Recorded answers show **"Modell: gpt-5-4-mini (aufgezeichnet)"**, but they are search excerpts that no model produced. | One expert question exposes this and costs all trust. | Remove it now. Label: "Aufgezeichnete Fundstellen". |
| 5 | A medication question gets the same "Das weiß ich nicht" as a knowledge gap. | The strongest trust moment is invisible; it looks like a miss, not a limit. | Separate **Grenze** state with referral. |
| 6 | "Mein Fall" starts empty, with 3 generic hard-coded steps and no office, form or link to the answer. | The promise "bis zur Inanspruchnahme" is not visible. | The path fills the case automatically. |
| 7 | Developer language on the user screen: "Backend erreichbar, Version 0.1.0", "Prüfsumme 45c4d2ae…", demo checkbox, "Strg+Enter". | Looks like a dev tool. | Move to presenter mode or a "Für Fachleute" details element. |
| 8 | Mobile: header takes 3 rows, tabs wrap, the answer starts below the fold, the answer page is about 3,200 px tall (375 px width). | Weak if a juror scans a QR code. | One-column path, compact header, collapsed sources. |
| 9 | Mixed address: "du" for Anna, "Sie" for Maria. Emoji avatars. Generic blue. | A public-service product should say "Sie" and not depend on emoji rendering. | Section 3. |
| 10 | Persona clash: our "Anna Berger, 47, pflegt ihre Mutter" has the same name as the **patient in the SV-Box Entlassungsbrief**. | Upload would show the "wrong" person. Also a chance: see section 1. | Rename the carer to **Lena Berger**; mother = Anna Berger. |

**Repo reality (checked 16:45), bigger than any UI issue:**
- `https://svagent.markusstoeger.com/` returns **Not Found**: the dashboard is not deployed. `/frage`, `/statistik`, `/quellen`, `/zustaendigkeit` return 404. The server still has only 61 PDF pages.
- The best assets are **not reachable by the UI yet**: the catalogue with 13 benefits, 7 forms, PDF prefill, document fact extraction (`private/feat/profile-documents`, not merged, not on `origin`), and an index of 812 laws / 14,244 legal units.
- **Nobody owns the agent loop.** `svc.openai_tools()` exists, but I found no `tool_calls` code on either branch. `/frage` is one question to one model call. "Autonomy" is the first jury criterion, so this gap matters (risk 2).
- The UC1 document's heading "Bewertungskriterien für Finaljury" has **no text** under it, only a logo follows. Ask the organisers.

**Confirm with the team in 5 minutes (I assumed these so you lose no time):**
1. Samuel can run the knowledge service locally tonight and record real tool outputs: *assumed yes*.
2. Who owns the agent loop? *Proposed: Samuel, 2 h time box, gate 22:00.*
3. May short quotes from the SV-Box letter appear on stage and in a public repo? *Assumed: stage yes, repo only after asking the organisers. Fallback: a self-written fictional letter.*
4. Final jury slot: your brief says 7 min, `NOTES.md` says 5. *Assumed 7; the section 1 table marks what to drop for 5.*
5. A confident German speaker presents, you drive the laptop: *assumed yes.*

---

## 1. Storyline

**Hero: Lena Berger (47, fictional)**, daughter of Anna Berger, who was just discharged. This single persona covers two
official scoring scenarios (Pflege, Case Manager nach Spital) and the task's example sentence. Check age and details against
the real letter. Lena appears only as a user; never show a persona picker on stage.

**Five wow moments (each maps to a criterion):**
1. **Only the necessary questions**, each with "Warum ich das frage" (intelligence, understandability).
2. **Letter to plan, with a visible limit:** "Ausdrücklich dokumentierte Empfehlungen: übernommen. Diagnosen, Befunde, Medikation: absichtlich nicht ausgewertet" (data use, limits).
3. **Unknown stays unknown:** "Die Beträge für 2026 stehen nicht in meinen Quellen, das sage ich Ihnen offen." Real entry in `unknowns` (uncertainty).
4. **Real PDF draft:** fields fill up, health fields and signature stay empty on purpose (time to value).
5. **Medication question → Grenze:** polite stop, referral, and the plan stays on screen (responsibility).

### 3-minute version (expert jury; the other 12 min are questions)

Replace `[N]` with numbers from the recorded run. Never invent numbers.

| Time | Screen / action | Spoken (German, short, say it freely) |
| --- | --- | --- |
| 0:00 | Start screen, one big input | „Lena Bergers Mutter kommt aus dem Spital. Lena kennt das Wort Pflegegeld gar nicht. Sie hat nur einen Satz." |
| 0:15 | Type or dictate: „Meine Mutter braucht jetzt Hilfe, was muss ich denn da machen?" | „Das ist der Satz aus Ihrer Aufgabenstellung." |
| 0:25 | Rückfragen: Bundesland, Pension von welcher Stelle, Entlassungsbrief vorhanden? | „Kein Formular. Nur Fragen, die den nächsten Schritt entscheiden. Bei jeder steht, warum." |
| 0:50 | „Beispielbrief verwenden" → Fakten with page and verbatim quote | „Der Lotse übernimmt nur, was ausdrücklich im Brief steht, wörtlich, mit Seite. Diagnosen und Befunde wertet er nicht aus. Das ist technisch geprüft, nicht nur versprochen." |
| 1:25 | Bündel: Pflegegeld, Hauskrankenpflege, Reha, Rezeptgebühr, Fahrtkosten | „Aus einem Satz und einem Brief werden [N] mögliche Wege. ‚Könnte passen', nie ‚Sie haben Anspruch'. Entscheiden tut die zuständige Stelle." |
| 1:50 | Open Pflegegeld, click chip **§ 25 BPGG**, trust rail opens | „Einfache Sprache vorne, Beleg dahinter. Angehörige dürfen den Antrag ohne Vollmacht stellen, das steht im Gesetz. Und hier: Die Beträge 2026 kennt er nicht, also sagt er das." |
| 2:15 | „Antrag vorbereiten" → fields fill, open PDF | „Ein echter Entwurf: [N] Felder vorausgefüllt, [N] fehlen, hier fragt er nach. Gesundheitsfragen und Unterschrift bleiben bei Lena." |
| 2:40 | In the question field: „Welches Medikament soll sie nehmen?" | „Und hier stoppt er. Er verweist an Ärztin, Arzt oder 1450. Der Plan bleibt." |
| 2:50 | Mein Fall: filled checklist | „Von einem Satz zu einem unterschriftsreifen Entwurf, jede Aussage mit Beleg. Die Medizin bleibt bei den Gesundheitsberufen." |

Then open the **Fachansicht** (tool protocol, sources) only when experts ask. They will.

### 7-minute version (final jury: less technical, more meaning)

| Time | Beat | Content |
| --- | --- | --- |
| 0:00–0:40 | Human problem | No screen, or start screen only. „Heute muss Lena selbst herausfinden, dass es Pflegegeld gibt, wer zuständig ist, welches Formular … und das in der schwersten Woche des Jahres." |
| 0:40–3:30 | Hero path | The 3-minute flow above, slower at the letter and the PDF. |
| 3:30–4:15 | **"Die Sprache der Person"** | Same plan: toggle Einfache Sprache, then English, then big font, then read aloud. Do not reload the page. |
| 4:15–4:50 | Flexibility | Second input, „Ich möchte etwas für meine Gesundheit tun": a different bundle, same method. |
| 4:50–5:40 | **Dachverband insights** | Topics and knowledge gaps. „Was der Lotse nicht beantworten kann, wird zum Arbeitsauftrag für die Wissensbasis. Es werden nur feste Themen gespeichert, nie die Frage selbst." |
| 5:40–6:30 | Path to production | One simple picture with 3 stages (section 5, Q7): information pilot without login → ID Austria and document upload → ELGA with consent, appointments, status. |
| 6:30–7:00 | Close | „Kein Chatbot, sondern ein Lotse. Er kennt die Wege, zeigt seine Belege und weiß, wo er aufhören muss." |

If only 5 minutes: drop the second scenario and shorten the problem to 20 s.

### Fallback ladder (decide at 09:30, not in front of the jury)

| Level | Trigger | What happens |
| --- | --- | --- |
| L0 Live | Hero passed 3 of 3 runs on venue Wi-Fi at 09:30 | Live endpoints with replay as a safety net. |
| L1 Replay | **Default if in doubt.** Or a request takes over 8 s | Same UI with real recorded tool outputs from the bundle; a small "Aufgezeichnet" badge on each block. |
| L2 Offline | No network at all | `npm run preview` on the laptop; replay must work with Wi-Fi off. Test exactly this at 08:30. |
| L3 Video | Laptop or browser problem | 3-min and 7-min video, local on 2 laptops and a USB stick. |
| L4 Paper | Projector dead | 5 printed A4 screenshots and the printed draft PDF. |

Sentence if a juror asks or something fails: **„Das hier ist die Aufzeichnung echter Werkzeug-Antworten von gestern Nacht. Live zeigen wir Ihnen gern diese Frage hier."** Then run one live search, which already works. Say it calmly, before they ask.

---

## 2. Screens at the end

Status: **LIVE** works today, **REC** real recorded tool output, **HAND** hand-written and reviewed, **LIVE?** only if deployed by the 22:00 gate.

| # | Screen / state | Shows | Data |
| --- | --- | --- | --- |
| 1 | **Start** | "Was ist passiert? Erzählen Sie es in Ihren Worten." Big input, mic button, 3 situation chips. Prototype line. | static |
| 2 | **Rückfragen** | Stepper at top: Verstehen → Nachfragen → Brief → Wege → Antrag → Erledigen. Max 3 questions as big buttons, each with "Warum ich das frage". | HAND (texts from `ask` in the form registry); routing REC or LIVE? |
| 3 | **Dokument** | Sample letter button. Two groups: "Übernommen" (facts with quote and page) and "Bewusst nicht ausgewertet" (a counter or sentence, never the content). Delete button. | REC (`extract_document_facts`; rule-based, runs without Azure) |
| 4 | **Wege (bundle)** | 3–5 cards: name, "Könnte passen, weil …", office, status chip "Laut Brief zu prüfen". | REC (`get_benefit`, facts) |
| 5 | **Leistung** | Plain summary, conditions with chips, office, form, documents, **"Was ich nicht weiß"**. | REC (`get_benefit`) |
| 6 | **Trust rail** (desktop right, mobile bottom sheet) | Quote in serif, source, page or §, `as_of`. Tab "Fachansicht": tool protocol, checksum. | REC; search LIVE |
| 7 | **Antrag** | Field list by state: ausgefüllt / fehlt, mit Frage / bitte bestätigen / bleibt bei Ihnen oder Ärztin / Unterschrift. "Entwurf als PDF". Watermark text "Entwurf". | REC (`prefill_form` and the real PDF, bundled locally) |
| 8 | **Mein Fall** | Auto-filled checklist with office and form, saved sources, print, `.ics` reminder, "Alles löschen". | Browser only, LIVE |
| 9 | **Grenze** | "Das kann und darf ich nicht beurteilen", who can help (Ärztin/Arzt, 1450, Notfall 144), offer to continue the plan. | HAND; client pattern, server later |
| 10 | **Nicht belegt** | "Dazu habe ich keinen Beleg", offer: search sources, ask the office. Feeds insights. | LIVE? or REC |
| 11 | **Frei fragen** | Small field under the plan, using the existing `AskPanel` logic with readable layout. | LIVE? (`/frage`), else search LIVE |
| 12 | **Insights** | Stat row, topics, knowledge gaps, sources inventory, test hit rate. Label "Testbetrieb". | LIVE? `/statistik`, `/quellen`, else REC; **only real runs** |
| 13 | **Presenter overlay** | Mode live/replay, reset, jump to a step. Invisible without `?praesentation=1`. | local |

**Cut or demote:**
- Persona login wall → small "Beispielperson" menu; keep 3 personas (Lena, Sabine, Olena), drop Maria (merged into Lena) and the guest button.
- "Quellen durchsuchen" tab → link inside the rail. Keep the code, it is the one reliable live piece.
- Status bar → presenter overlay. Demo checkbox → presenter overlay.
- **Not building:** real appointment booking and facility finder (no data source). Instead a "Für den Termin vorbereiten" list and `.ics`; name them as Stage 3 on the roadmap. No fake calendar slots, no fake facility list.

---

## 3. Visual concept: "ruhige Behörde mit Rückgrat"

**Tone:** a calm, competent counsellor. "Sie". Short sentences. Never cheerful about illness; no exclamation marks, no chat bubbles, no robot icon.

**Colour** (replace in `:root`; no new hues elsewhere). Deep teal sits close to the sector without copying anyone.

```css
--farbe-marke:#0f6b5c; --farbe-marke-dunkel:#0a4f44; --farbe-marke-hell:#e3f1ee;
--farbe-grund:#f7f6f2; --farbe-flaeche:#fff; --farbe-text:#1b2a2f; --farbe-text-leise:#4c5a5f; --farbe-rand:#d5d8d4;
/* Trust vocabulary: exactly four states, used everywhere */
--belegt:#17724a;  --belegt-grund:#e7f4ec;   /* Beleg vorhanden */
--pruefen:#8a5300; --pruefen-grund:#fff3dd;  /* laut Brief zu prüfen, bitte bestätigen */
--offen:#566066;   --offen-grund:#eef0ef;    /* weiß ich nicht: dashed border */
--grenze:#5d3a8c;  --grenze-grund:#f0eaf8;   /* medical limit: violet, not red, it is not an error */
```

Use no percent confidence scores: they would be invented. Check AA contrast on all pairs in the final CSS.

**Do not use the Dachverband or SV logo**, and do not imitate official sites. Header: "SV-Lotse, Prototyp der KI Challenge 2026. Kein offizielles Angebot."

**Typography: two voices, a cheap idea with a strong effect.**
- The Lotse speaks in `"Segoe UI Variable","Segoe UI",system-ui`.
- Original documents speak in `Georgia,serif`, with a teal left border. Viewers learn within seconds: serif means "this is literally the source".
- Base 18 px (`html{font-size:112.5%}`), text width max `68ch`, h1 2rem. No web fonts: they must work offline.

**Route line as the signature:** a vertical line with nodes on the path (a horizontal compact stepper on mobile). Done nodes are filled. CSS only. Replaces tabs as the main navigation.

**Icons:** one `Icon.jsx` with about 10 inline SVGs, stroke 1.75: route, document, shield-check, question, pause-hand (Grenze), building, form, calendar, speaker, mic. Replace emoji avatars with initials circles.

**Motion: only where it means something.** All in CSS, wrapped in `@media (prefers-reduced-motion: no-preference)`.
- Step change: fade and 8 px rise, 200 ms.
- Open source: highlight sweep across the quote, 600 ms (`background-size` on `mark`).
- **Form filling: fields appear with 50 ms stagger.** This is the single "wow" animation.
- No typewriter effect, no spinner over 1 s without text: "Suche in den Quellen …", "Prüfe Zitat wörtlich …".

**Trust patterns:**
- **Beleg-Chip** after each claim: `§ 25 BPGG`, `Serviceratgeber S. 31`, `Ihr Brief S. 7`. Opens the rail.
- **"Was ich nicht weiß"** is a fixed block on every benefit (dashed, grey), even when short.
- **Wording rule:** never "Sie haben Anspruch". Use "Könnte passen, weil …" and "Das entscheidet: [Stelle]".
- **Field states** in the form use the same 4 trust colours.
- **"Daten dieser Sitzung löschen"** always visible once a document exists (`DELETE /v1/session` when live).
- **Fachansicht:** collapsed `<details>` with tool calls, checksum, model name, `as_of`, for experts only.
- **Recorded data:** small outlined "Aufgezeichnet" chip on the block, always.

**Accessibility:**
- Existing: labels, focus, `aria-live`, font switch (keep, make it an "A / A+" control). Add 44 px targets; keep stepper and rail keyboard-reachable; set `lang` when the language changes.
- **Einfache Sprache:** a toggle swapping hand-reviewed hero text (`text.standard` / `text.einfach`). Do not generate live on stage.
- **Languages:** hero path in DE and EN (add UK/Ukrainian only if time remains). Note: "Maschinell übersetzt und geprüft; rechtlich gilt das deutsche Original." Quotes stay in German with the translation beside them, an honest detail experts like.
- **Voice:** read aloud via `speechSynthesis` (works offline; test the German voice on the demo laptop). Dictation via `SpeechRecognition` only as an enhancement (Chrome/Edge, needs network, audio leaves the browser): if unavailable, hide the mic; never crash.

---

## 4. Ranked build list

Net time for you: ~9.5 h of the 14.5 h to freeze, with sleep 00:30–05:00. Value 1–5; V/h = value per hour. Each row: one Sonnet session, one commit, `npm run build`, browser check.

| Rank | Item | Value | Hours | V/h | Depends on |
| --- | --- | --- | --- | --- | --- |
| 1 | **Truth fixes:** remove model label on recordings, rename to Lena, "Sie" everywhere, hide dev text, drop "Strg+Enter" | 5 | 0.5 | 10 | none |
| 2 | **Grenze + Nicht belegt** states with referral; client pattern (Medikament, Dosis, Tablette, Diagnose, Symptom, Schmerzen, Therapie, "was habe ich") | 5 | 0.5 | 10 | Person 3 reviews wording |
| 3 | **Replay layer:** `lotse.js` adapter (`modus: live/replay`, 8 s timeout → replay) and `mock/pfad-lena.json` | 5 | 0.75 | 6.7 | **Samuel: fixtures by 20:00** (see below) |
| 4 | **Visual foundation:** tokens, type, Icon.jsx, header, trust chips, route line | 4 | 0.75 | 5.3 | none |
| 5 | **Lotse-Pfad core:** Start → Rückfragen → Wege → Leistung → rail | 5 | 1.5 | 3.3 | rows 3–4 (use a draft JSON until 20:00) |
| 6 | **Dokument step** (sample letter, facts, "nicht ausgewertet") | 5 | 1 | 5 | fixture; organisers' OK or fictional letter |
| 7 | **Antrag preview + real PDF** with stagger | 5 | 1 | 5 | fixture plus PDF from Samuel |
| 8 | **Mein Fall filled by the path**, `.ics`, delete | 4 | 0.5 | 8 | row 5 |
| 9 | **Presenter mode:** `?praesentation=1`, reset, jump, keys `R`, `1–6`, `L` | 4 | 0.5 | 8 | row 3 |
| 10 | **README + submission check** (solution, run, dependencies, config, limits; yaml exists on `origin/main`) | 5 (mandatory) | 0.5 | 10 | Markus: merge order |
| 11 | **Backup video** (08:00, after freeze) | 4 | 0.5 | 8 | rows 1–9 |
| — | **CUT LINE 1: must be done at 00:30, sum 8 h. Below this only if the rows above are clean.** | | | | |
| 12 | **Insights view** | 4 (final jury: 5) | 0.75 | 5.3 | Markus: `/statistik` deployed or recorded; Person 3: real test runs |
| 13 | **Simple language + EN** for the hero path | 4 | 0.75 | 5.3 | Person 3 reviews |
| 14 | **Read aloud** | 2 | 0.25 | 8 | none |
| — | **CUT LINE 2: below this only with time left over before 06:30.** | | | | |
| 15 | Live wiring of `/frage`, search in rail | 3 | 0.75 | 4 | Markus deployed by 22:00 |
| 16 | Dictation | 2 | 0.25 | 8 | browser check; high risk on venue Wi-Fi |
| 17 | Real upload of arbitrary files | 2 | 1 | 2 | **Do not build on a public URL:** real health data could land on a demo server. Sample button only. |
| 18 | Second and third persona paths | 2 | 0.5 | 4 | Samuel fixtures |

### Asks for the other two (send now)

**Samuel (knowledge), by 20:00, the most important item of the night:** run the hero locally and save the **real** JSON:
- `get_benefit` for pflegegeld, medizinische_rehabilitation, medizinische_hauskrankenpflege, rezeptgebuehrenbefreiung, fahrtkostenzuschuss (use actual IDs)
- `extract_document_facts` for the letter
- `prefill_form` (`pva_pflegegeld`) with the fictional values, and the resulting draft PDF
- `search_knowledge` for the hero sentence and `list_sources`
- Also: push `feat/profile-documents` to `origin`.

**Samuel or Markus, gate 22:00: a minimal agent loop** (Azure + `svc.openai_tools()`, max 6 tool calls, tool output kept out of the final text). Goal: one real run from hero sentence to tools called, saved as JSON with token usage. Shown under "Fachansicht" as *"Was der Lotse getan hat"*. Time box 2 h. **If it fails, do not fake it:** say "Die Abfolge ist in diesem Prototyp vorgegeben; die Werkzeuge sind fertig für den Agenten."

**Markus (backend), by 22:00:**
- Deploy `codex/backend-ausbau`; switch the tracked branch; check the server's Node version; get the dashboard on `/` (currently Not Found).
- If `knowledge/` can't be deployed tonight, say so at 22:00 and we stay on replay for those parts.
- Log `usage` tokens for cost (section 5, Q6).

**Person 3 (knowledge quality):**
- Review all hero copy at 22:00 and 07:00, especially the wording rule and limits.
- Grow `wissen/testfragen.yaml` from 6 to ~30 questions tonight (today: 6/6 "kleiner Regressionstest", not a benchmark), including 10 trap questions (medication, diagnosis). A real number "x von 30 mit richtiger Quelle" beats any slide.
- Run the set against the deployed server so `/statistik` has real, honest data.

### Timeline

| Time | You | Gate |
| --- | --- | --- |
| 17:00–18:45 | Rows 1, 2, 4 | |
| 18:45–21:00 | Rows 3, 5, with draft JSON until the fixtures arrive | **20:00: Samuel's fixtures in** |
| 21:00–23:00 | Rows 6, 7 | **22:00: live or replay decision, agent run. ~23:00: Opus UI review** |
| 23:00–00:30 | Rows 8, 9, 10 skeleton; tag `demo-stable`; first full run-through | Cut line 1 |
| 00:30–05:00 | Sleep. Stagger: someone awake until 02:00, someone up at 05:00 | |
| 05:00–06:30 | Rows 12, 13, 14 | |
| 06:30–07:00 | Mobile and beamer check, README final | **07:00 freeze: after this only reverts and text typos** |
| 07:00–08:30 | Merge into `KIChallenge/ukat`, clean clone test, offline test | Owner named in advance |
| 08:00 | Record video | |
| 09:00 / 09:30 | Rehearsal twice, with a timer / live or replay decision | |

---

## 5. The 8 hardest questions

| # | Question | Answer (short) | UI support |
| --- | --- | --- | --- |
| 1 | **Halluzinationen?** | "Das Modell darf bei uns nicht frei behaupten. `/frage` veröffentlicht nur Zitate, die serverseitig wörtlich im Quelltext gefunden wurden; sonst sagt es ‚Das weiß ich nicht'. Die Leistungstexte sind kuratiert, jede Aussage muss beim Build auf ein Gesetz oder eine Seite zeigen, sonst schlägt der Build fehl. Ein echtes Zitat beweist aber noch nicht Relevanz; deshalb bleibt die Entscheidung bei der Stelle, und wir messen mit einem Testfragenset." | Chips, rail with quote, test number on Insights. |
| 2 | **Wie sichern Sie die medizinische Grenze?** | "Mehrschichtig. Der Extraktor liest nur Empfehlungs- und Aufgabenabschnitte, Befund-, Medikations- und Diagnoseabschnitte überspringt er. Ein Filter prüft freien Text auf Diagnosevokabular und ICD-Codes. Zusammenfassungen sind feste Vorlagen, kein Modelltext. Gesundheitsfelder im Formular werden nie aus Dokumenten gefüllt. Restrisiko: Fragen im Klartext; da testen wir Fangfragen." | "Bewusst nicht ausgewertet", empty health fields, Grenze screen. |
| 3 | **Datenschutz bei Gesundheitsdaten?** | "Prototyp: nur fiktive Daten, keine Konten, Sitzung läuft nach 24 h ab, Löschen jederzeit, Statistik speichert nur feste Themen, nie die Frage. Ehrlich: Fragen gehen an Azure, Suchanfragen an einen Embedding-Dienst. Für Produktion: EU-Hosting (wie das Azure-Deployment; konkrete Region und Vertrag prüfen), EU- oder Eigen-Embeddings, Datenschutz-Folgenabschätzung, Art. 9 DSGVO, Einwilligung pro Dokument. KI-Verordnung: Der Lotse entscheidet nicht über Ansprüche; wir würden die Hochrisiko-Einstufung trotzdem früh rechtlich prüfen." | Delete button, "Was wird übertragen?" drawer, no real uploads. |
| 4 | **ID Austria und ELGA?** | "Heute Demo-Anmeldung, `X-Session-Id` ist ausdrücklich keine Authentifizierung. ID Austria ersetzt das über einen standardisierten Login. ELGA: kein direkter Zugriff im Prototyp, die Person lädt selbst hoch. Später ruft sie mit eigener Zustimmung Dokumente ab; dafür braucht es rechtliche Grundlage und Abstimmung mit den Betreibern, das entscheiden nicht wir." | Roadmap, login hint text. |
| 5 | **Skaliert das?** | "Teilweise belegt. Frontend statisch, Werkzeuge lesend und zustandslos, Fall im Browser. Heute bewusst klein: 10 KI-Aufrufe pro Minute, 2 gleichzeitig, eingebettetes Qdrant für einen Prozess. Für Produktion: Qdrant-Server, mehrere Instanzen, Warteschlange. Lasttest haben wir nicht gemacht. Die meisten Anfragen brauchen kein teures Modell, weil der Katalog vorab geprüft ist." | Fachansicht. |
| 6 | **Was kostet das?** | "Gemessen, nicht geschätzt: ein Lotse-Fall in unserem Testlauf brauchte [N] Tokens, also [€ aus der echten Preisliste]." **If unmeasured:** "Noch nicht gemessen. Die Stellschraube: ein kleines Modell nur fürs Routing, Texte aus dem Katalog, Limits sind schon eingebaut." | Tokens in Fachansicht. Markus logs `usage`. Never invent a price. |
| 7 | **Wer pflegt die Wissensbasis, wie bleibt sie aktuell?** | "Fachredaktion beim Träger, nicht das Modell. Katalog ist YAML mit `as_of`, Rechtstexte kommen aus der SozDok, Build schlägt bei fehlender Quelle fehl. Insights zeigen Wissenslücken als Arbeitsliste. Noch offen: automatische Warnung bei geänderten Rechtsquellen. Pfad: Stufe 1 Info-Pilot ohne Login (schnellster Nutzen, öffentliche Quellen) → Stufe 2 ID Austria und Dokumente → Stufe 3 ELGA, Termine, Status." | `as_of` in rail, gaps, source inventory. |
| 8 | **Was davon ist echt, was Demo? Ist das überhaupt KI? Wer haftet?** | "Klar getrennt, jede aufgezeichnete Karte ist gekennzeichnet. Echt sind [Liste vom 09:30-Stand]. KI dort, wo sie sicher ist: Anliegen verstehen, passende Werkzeuge wählen, nachfragen. Nicht beim Formulieren von Rechtsaussagen. Haftung: Orientierung, keine Entscheidung; verbindlich ist die Stelle. Der Mensch prüft und unterschreibt." | "Aufgezeichnet" chips, tool protocol. |

Rule for all: "Das wissen wir noch nicht" is a good answer here, since the product's own values are honest limits. Prepare the **named** list of what is live on Friday at 09:30.

---

## 6. Top 5 risks

| # | Risk | Concrete mitigation |
| --- | --- | --- |
| 1 | **The hero content is not reachable in time** (branches not merged, dashboard not deployed, Azure). | The UI never depends on it: fixtures at 20:00, bundle offline, hard gate at 22:00. Deployment is a bonus. |
| 2 | **"Das ist ja nur eine Regelmaschine mit Aufzeichnungen"**: no visible AI or autonomy. | Agent loop run recorded by 22:00 and shown in Fachansicht; one truly live moment on stage (search or `/frage`). If no agent: say so first, show the tools ready for one. |
| 3 | **A beginner breaks the working app at night.** | One commit per row; tag `demo-stable` after each working run-through; cut lines fixed; after 07:00 only `git revert` and copy fixes; no dependency changes at all. |
| 4 | **A boundary slip on stage**: "Sie haben Anspruch", an explained medical term from a quote, or a juror's own trick question. | Person 3 reviews copy twice; Grenze pattern tested with the 10 trap questions; quotes are shown but never explained. With juror input, use the free-question field and rehearse the answer "Das ist eine Grenze". |
| 5 | **Submission failure or leak:** missing code in the public repo, SV-Box data or a secret in public, the private branch forgotten. | Named owner; 07:30 merge; 08:30 clean clone from `KIChallenge/ukat`, follow only the README; secret scan; no SV-Box PDFs in repo; check fixtures for data release. Note: the UC docx in the repo root contains the SV-Box password in plain text, and the example docx shows the Azure endpoint; ask Markus whether these should stay public. |

---

## 7. Opus checkpoints (new session each, Medium effort)

| When | Purpose | Prepare |
| --- | --- | --- |
| **~23:00: UI review** | "What looks weak for a jury?" Prioritized list of max 10 fixes under 30 min each | Screenshots of all section 2 screens: 1440×900, 375×812, one at 125 % font. This file. |
| **~05:00: talk track** | Finalize sentences with **real** numbers; tune for 3 and 7 min; sharpen section 5 | Final fixtures, real `[N]` values, the named list of live vs recorded, token count, test hit rate, who presents and their German level, final-jury rules from the organisers. |
| **07:00: last UI check** | Only "must fix before freeze ends" | Same screenshots, from the deployed or preview build, on the actual demo laptop. |
| Skip unless blocked | Architecture (e.g. agent loop design) | Only if the 22:00 gate is stuck: logs and exact error. High effort, once. |

**Prompt:** "Read `frontend/NOTES.md` and `frontend/DEMO-PLAN.md`. Here are the screenshots and real numbers. Review only, no code. Give a ranked list, each item with effort under 30 minutes. Be blunt." Write the decisions back here, and implement them with Sonnet.
