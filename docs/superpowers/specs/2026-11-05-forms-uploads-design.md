# Uploads and confirmed form drafts in the chat

Markus explicitly reassigns frontend implementation from Samuel to Codex and adds
document uploads. The already approved flow is: upload, inspect extracted facts,
confirm actual form values, create and download a PDF draft. This builds on the
existing cookie/CSRF demo endpoints; no new authentication or backend schema.

Use the existing restrained SV colours, typography and buttons. Two composer
actions, “Dokument hochladen” and “Formular vorbereiten”, open an accessible native
dialog, full width on small screens. A separate page would break the conversation;
putting all fields into messages would clutter it. The dialog keeps the chat in
place, with clear documents/forms tabs, status, errors and explicit actions.

Documents accept PDF/JPEG/PNG, maximum 15 MiB/30 pages as enforced by the backend.
The upload is explicit after the synthetic-demo acknowledgement. Display
processing/ready/unsupported/failed states, evidence page/quote and truncated or
empty extraction. Existing documents can be loaded after a reload. No diagnoses,
medication advice, or document contents inserted into public search, chat history,
localStorage, logs or URLs. Source references and clear access/size errors remain.

Forms are discovered through list_forms and get_form. Load paginated fields for
applicant/representative sections; institution/physician/signature fields remain
read-only. Identity facts can be offered only as visible, individually adopted
suggestions for applicant fields; never for health-related or other-person fields.
Multiple conflicting suggestions require an explicit user choice. No inferred or
silently confirmed values. The final checkbox confirms every visible entered
value; subsequent edits invalidate confirmation and an earlier PDF link.

Send only the reviewed nonempty explicit field values with origin user_stated and
use_profile=false. Do not pass document_ids for implicit autofill. New PDF drafts
are created from the current values, avoiding stale stored values after clearing
an input. Show filled/missing_required/needs_confirmation/conflicts/rejected and
left_for_others. Download incomplete drafts only with their incomplete status
visible. Never sign, submit or claim approval. Fetch PDF as a same-origin blob,
offer a stable draft filename, release blob URLs when replaced/unmounted.

All operations use the current chat's backend session. Create an empty local chat
when the first action is an upload; its owner must match the subsequent streamed
chat owner. Modal state is discarded across chat/account changes and never saved
in chat records. Disable competing actions during work, bound requests, discard
late responses on unmount. The public planner remains restricted to public tools;
uploaded facts are inspected in this private panel and used only after review.

Acceptance: real synthetic PDF upload -> evidence displayed -> identity value
adopted/confirmed -> actual Pflegegeld PDF field filled -> downloadable draft;
duplicate quote block stays absent and source reader works with Samuel's fix.
Check desktop/narrow layout, keyboard dialog focus, invalid files, empty/error
responses and existing chat streaming. Publicly deploy only after build, tests,
review and browser verification; preserve previous frontend build for rollback.
