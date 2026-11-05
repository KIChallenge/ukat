# Demo chat without login

Markus replaced the account/password decision with a demo without login.
Scope: streaming answers, browser-scoped conversation memory, existing private
upload/extraction/form tools accessible in a deliberately enabled synthetic demo.
No username/password subsystem. Frontend implementation remains with Yehor.

## Browser session and memory

An explicit `POST /api/v1/demo/session` starts an anonymous, server-generated
session after `{synthetic_only: true}` acknowledgement. Default disabled through
`SV_DEMO_ENABLED=false`. A random HttpOnly, SameSite=Strict cookie identifies the
browser; only a SHA-256 digest is stored. Production cookies require HTTPS.
The response supplies a separate CSRF token; mutations require it and an allowed
Origin. MCP never accepts this browser cookie. A second browser has a separate
principal and cannot read the first browser's documents or drafts.

One conversation per demo browser, persisted in backend-owned SQLite outside Git.
History is retained until cleared or the browser session expires (30 days).
The last six completed turns (bounded context) may be sent to Azure to resolve
follow-up questions. History is untrusted context, never evidence. Memory includes
completed question/answer pairs only; it does not infer confirmed form fields.
Deleting the demo session revokes it, clears conversation memory and deletes its
Knowledge private records. Aborted generations do not create completed turns.
Private Knowledge documents/profiles/PDF drafts keep their existing 24h TTL.
The demo uses fictional/anonymized challenge inputs, not real patient accounts.

## Streaming and retrieval

Existing JSON `/api/v1/frage` remains compatible. New session-scoped
`POST /api/v1/chat/stream` sends SSE: status, sources, explanation_delta,
result, error, done. `sources` contains only already validated original quotes.
The separate explanation uses real Azure text deltas; it is labelled as an
unverified AI paraphrase. A failed/interrupted explanation never becomes a
completed answer in history. The UI clears partial text on error/abort.

A bounded Azure context-resolution call turns a follow-up into a standalone
search question. Browser-session searches run keyword-only: neither conversation
history nor query/document/form text is embedded by Voyage. Public anonymous
MCP/REST keeps the current hybrid search. The public agent remains restricted to
public tools and uses the keyword-only dispatcher in the demo chat.
Cancellation closes the Azure stream. Azure usage is recorded when supplied;
missing/interrupted usage stays unknown, never estimated. Stream payloads never
contain credentials, model tool JSON, document contents or profile arguments.

## Forms

The browser session is accepted for REST private tools, upload and owned PDF
read only, with CSRF protection on mutations. Existing Bearer demo integration
continues. Explicit UI calls perform extract/profile/prefill; the public agent
cannot silently write form values. Display missing/rejected/conflicting values,
needs_confirmation, fields reserved for a doctor/institution and the PDF draft.
No signing, representation of submission, or actual application submission.
There is no automatic grant of private tools to ChatGPT via dashboard cookies.

## Acceptance

No login endpoints. Sessions isolated and revocable; Origin/CSRF enforced;
private MCP unaffected; memory survives app reload but no cross-browser access;
follow-up context sent only to Azure; demo search never calls Voyage; real SSE
chunks and provider usage parsing; abort/error not saved; original quotation
checks retained. Full backend + Knowledge tests and independent security review
before push. Public activation requires matching parser/index release and Yehor's
UI integration. Until then live deployment remains pinned and unchanged.
