# Evaluation (step 6)

`knowledge/eval/scenarios.yaml` holds 53 cases from the use-case scenarios
(Pflege, nach dem Spital, Kind, Gesundheitsförderung, Kosten, Fahrten) plus
filter and medical-boundary checks. `sv-knowledge eval` runs them directly
against the library – no backend, no LLM answer generation.

```sh
cd knowledge
uv run sv-knowledge eval                        # table + summary
uv run sv-knowledge eval --json report.json     # full report
uv run sv-knowledge eval --only document        # one case type
uv run sv-knowledge eval --min-pass 0.95        # exit 1 below this pass rate (CI)
uv run sv-knowledge eval --export-backend eval/testfragen.backend.yaml
```

## Case types

| Type | Checks | Cases |
| --- | --- | --- |
| `search` | The source that actually answers the question is among the top 6 results of `search_knowledge` (optionally with a verbatim quote in the returned passage). Filter cases: forbidden citations must not appear. | 42 |
| `benefits` | `list_benefits` for a life situation returns the expected bundle (and nothing region-inappropriate, e.g. no FSW benefit in Tirol). | 6 |
| `document` | Fact extraction on the real SV-Box findings: expected recommendations, tasks, support needs and identity facts present; no fact quoting the diagnosis, medication or findings; imaging findings yield no recommendations at all; every summary passes the medical filter. | 5 |

Expected sources were chosen by reading the source text, not from search
output. Where several sources state the same thing (a law section, its
guideline and the catalogue entry built from it), all of them are accepted
(`any_of`) – each alternative is checked against the text.

## Result (live index, Voyage 4 large, 5 November 2026)

| | Cases | Passed |
| --- | --- | --- |
| Search | 42 | 42 |
| Benefit bundles | 6 | 6 |
| Documents / medical boundary | 5 | 5 |
| **Total** | **53** | **53** |

Search: the answering source is at rank 1 in 26 of 40 cases with an
expectation, within the top 2 in 35; MRR of the first expectation 0.80.
Median search latency with uncached query embeddings ≈ 0.4 s.

Documents: discharge letter 32 facts (10 recommendations, 7 tasks, 6 support
needs, 9 identity), no diagnosis/medication/finding in any fact; ultrasound and
both X-ray findings: identity only; vaccination record: 8 vaccinations.

### Found and fixed by the evaluation

1. **Specialist laws lost in the fusion.** Specialist-tier texts have keyword
   vectors only; with weighted fusion (keywords × 0.6) the Turkey agreement –
   ranked #1 by keywords – disappeared behind EU regulations that have both
   channels. A point without a dense vector now counts its keyword rank fully
   (`channel_weight`). MRR rose from 0.71 to 0.80 with no regressions.
2. **Citations "… KEIN-0".** 104 legal texts without a section number were
   cited with an internal suffix ("Richtlinie des BMSG zu § 21a BPGG KEIN-0");
   they are now cited by their name.

### Known weak spots

- `reha-zuzahlung` finds the right guide page only at rank 6: in top-5
  evaluations (backend default) it fails. Use `--top-k 6` for identical results.
- For a page that covers several topics, the returned window can show a
  different part of the page than the one that answers (Eltern-Kind-Pass page);
  the catalogue entry answers correctly at rank 1.
- The cases were written by us; a domain review (e.g. Sozialberatung) would
  strengthen the expectations.

## What this does not measure

Retrieval and extraction quality against expected sources. Not the wording or
correctness of generated answers (`/api/v1/frage`, ChatGPT via MCP) – that
needs an LLM-graded or human review of answers.

## Backend format

`eval/testfragen.backend.yaml` is generated (do not edit) for
`backend/evaluate.py`: the 14 search cases without filters or alternatives,
because that script calls `search_knowledge` with query and limit only.

```sh
python -m backend.evaluate --fragen knowledge/eval/testfragen.backend.yaml --top-k 6
```
