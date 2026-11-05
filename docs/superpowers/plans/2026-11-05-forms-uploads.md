# Forms and Uploads Implementation Plan

**Goal:** Upload synthetic demo documents and create confirmed, downloadable form
drafts from the existing chat frontend.

**Architecture:** A private API module and pure form-value model support focused
document/form UI components inside a native dialog. ChatApp/useChats own session
and chat integration. Existing backend endpoints and policies stay unchanged.

**Tech Stack:** Existing React/Vite, native dialog, fetch/FormData/Blob, node:test.
No new runtime dependencies.

## Global Constraints

- Work only in the private repository; build on d87bd75 including Samuel's CSRF fix.
- Synthetic/anonymised demo examples only. Never persist upload facts or form
  values in chat storage, browser storage, logs or committed fixtures.
- Cookie + CSRF for POST; no Content-Type on FormData; same-origin PDF GET.
- 15 MiB PDF/JPEG/PNG; surface backend processing/empty/error/truncated states.
- User-confirmed values only. No institution/signature fields, no health-related
  document suggestions, no unconfirmed fact silently labelled user_stated.
- Current chat session owner; no private tools through the public planner.
- Preserve existing SV UI, responsive and keyboard accessible; preserve rollback.
- Full backend/knowledge tests before each push; real public UI acceptance.

## Tasks

- [x] 1. Private API and value model: frontend/src/api/private.js and
  frontend/src/forms/model.js; node:test covers size/type rejection before fetch,
  pagination progress, nonempty reviewed values, booleans, blocked policies,
  health/subject exclusions and conflicting identity facts. Injectable transport
  tests cover FormData vs JSON, PDF bytes/content type and error handling.
- [x] 2. Private panel UI: documents list/upload/facts/evidence, form discovery,
  paginated sections, typed fields and suggestions, explicit confirmation,
  complete draft-status display and PDF download. Separate focused components
  and styles; no model-only “successful” mock UI.
- [x] 3. Integration: native dialog toolbar and useChats ensure-active-chat helper
  reuse the exact chat-owner format. Clear transient private state on chat changes,
  suppress stale responses and prevent overlapping mutations. Review boundaries.
- [ ] 4. Verify: node tests, full Python suite, frontend build, actual browser
  synthetic upload/form/PDF and conversational regression; desktop and narrow UI.
- [ ] 5. PR and deploy exact reviewed frontend revision with rollback; confirm
  public assets/backend health and real public UI. Update shared tasks/status.

Approved follow-up: direct affirmative chat requests to fill a form navigate to
the confirmed form workflow instead of knowledge retrieval. They never fill or
submit data by themselves. Photo OCR correction in Knowledge was separately
approved after a real provider refusal was falsely stored as successfully read.
New structured transcription rejects incomplete/refused/unreadable results. The
existing index/parser, API contracts, credentials and private-store schema remain
unchanged. Local actual PDF flow and390px layout pass; real changed-code Azure PNG
probe extracts8verified facts. Public feature acceptance remains pending.
