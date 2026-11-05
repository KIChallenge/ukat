# Conversational answers implementation plan

**Goal:** Answer Markus' care-help scenario naturally without generated meta-headings
or repeated quotations, while retaining source and privacy safeguards.

**Architecture:** Update stream, personalized JSON and evidence-selection prompts.
No API shape, quote validator, Knowledge handler or frontend edit.

**Validation:** Existing full Python suite; real Azure reproduction before/after
using the synthetic question. Assert absence of the reported generated headings and
meta-language, distinct source citations and explanation, and inspect whether selected
quotes retain special-condition context. Existing tests cover invalid evidence and
provider/stream failures. Do not add prompt-string mirror tests.

- [x] Reproduce and retain baseline outside Git; review evidence context.
- [x] Update minimal backend prompts and run complete tests.
- [x] Exercise real Azure scenario and review independently.
- [ ] Push only backend/docs changes and open PR against private main.
- [ ] Verify merge/deployment separately; preserve rollback and report live status.
