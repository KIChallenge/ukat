# LinkedIn post (drafts)

Replace `<REPO-LINK>` with the public repository URL before posting. Do not claim a prize or ranking.

## English

At the KI Challenge 2026 of the Austrian social insurance in Vienna, our team of three students built
**SV-Lotse** in about 30 hours: an AI assistant that guides people from a life situation to the right benefit,
office, form and document.

What mattered most to us was trust. Every statement comes with a quote that is checked against the official source
before it is shown; if the sources say nothing, the assistant says "I don't know". It never gives diagnoses or medical
advice. And because many users are over 50, a helper can scan a QR code and watch along on their own phone —
read-only, end-to-end encrypted — pointing at things with a red laser dot.

I built the frontend foundation and this "companion mode". After the event I fixed what went wrong in our live demo
and made the whole project start with one command on a laptop, even without the event infrastructure.

Thanks to Samuel Konrad and Markus Stoeger for an intense two days.

Code and screenshots: <REPO-LINK>

#AI #DigitalInclusion #Hackathon #React #FastAPI #SocialInsurance

## Deutsch

Bei der KI Challenge 2026 der österreichischen Sozialversicherung in Wien haben wir als Team von drei Studierenden
in rund 30 Stunden den **SV-Lotsen** gebaut: einen KI-Assistenten, der von der Lebenslage zur passenden Leistung,
Stelle, zum Formular und Dokument führt.

Am wichtigsten war uns Vertrauen: Jede Aussage hat ein Zitat, das vor der Anzeige mit der offiziellen Quelle
abgeglichen wird. Steht nichts in den Quellen, sagt der Lotse „Das weiß ich nicht“. Diagnosen oder medizinische
Ratschläge gibt er nie. Und weil viele Nutzerinnen und Nutzer über 50 sind, kann eine Vertrauensperson per QR-Code
am eigenen Handy mitschauen – nur lesen, Ende-zu-Ende verschlüsselt – und mit einem roten Laserpunkt zeigen.

Ich habe die Frontend-Grundlage und diesen Begleiter-Modus gebaut. Nach der Challenge habe ich behoben, was in
unserer Live-Demo schiefging, und das Projekt mit einem Befehl lokal startbar gemacht – auch ohne Event-Server.

Danke an Samuel Konrad und Markus Stoeger für zwei intensive Tage.

Code und Screenshots: <REPO-LINK>

## Five bullet points (CV / project section)

- Built an AI guide for Austrian social insurance benefits in a 3-person team at the KI Challenge 2026 (Use Case 1).
- Trust by design: technically verified quotes, explicit "I don't know", fixed medical limit, user-deletable memory.
- Designed and implemented a read-only, end-to-end-encrypted companion mode (QR code, live mirror, shared laser pointer) for helpers of older users.
- Frontend in React 19 / Vite 8 against a FastAPI backend with SSE streaming, CSRF-protected demo sessions and an MCP endpoint.
- Post-event: reproduced and fixed three demo failures with regression tests, added diagnostics and a one-command offline-capable local start.
