# Knowledge tools (step 3)

Implemented tools from the [contract](tool-contracts.md), served from the
knowledge base described in [knowledge-base.md](knowledge-base.md):

| Tool | What it returns |
| --- | --- |
| `search_knowledge` | Ranked passages from benefits, laws, guide, fee schedules, EKO with citation, text window and `read` reference |
| `read_law_section` | In-force text of one legal unit, cross-references, previous/next section |
| `read_source_page` | One PDF page (service guide, fee schedules) with printed page numbers |
| `list_sources` | Inventory of all sources with tier and data date |
| `list_benefits` / `get_benefit` | Curated benefit catalogue (13 entries), every statement with a source |
| `lookup_medication` | EKO box, approval (RE1/RE2), restriction codes with legend text – administrative facts only |

Form tools (`list_forms`, `get_form`, `prefill_form`) are described in
[forms.md](forms.md); profile and document tools follow in step 5.

## Use from the backend

```python
from sv_knowledge.tools import KnowledgeService
from sv_knowledge.api import create_router

svc = KnowledgeService.from_env()                 # reads knowledge/.env or the environment
svc.call("search_knowledge", {"query": "Wer zahlt die Fahrt zur Bestrahlung?"})
svc.openai_tools()                                # Chat Completions function definitions (Azure)
app.include_router(create_router(svc), prefix="/api")   # POST /api/v1/tools/{name}
```

`call()` never raises: it returns the contract response or
`{"error": {code, message, retryable}}`. Arguments are validated against the
contract schema (unknown fields, `null`, wrong types → `invalid_arguments`).
HTTP status codes follow the contract error table.

Standalone for development:

```sh
uv run sv-knowledge serve --port 8770          # GET /health, GET /v1/tools, POST /v1/tools/{name}
uv run sv-knowledge call get_benefit '{"benefit_id": "pflegegeld"}'
```

### Server without Docker

Set `QDRANT_PATH` to a writable directory: Qdrant then runs **embedded** in the
Python process (verified: hybrid queries, RRF and payload filters work the same).
Embedded mode allows one process at a time; with several uvicorn workers use a
Qdrant server (`QDRANT_URL`) instead.

```sh
export SV_DATA_DIR=/srv/svagent/data         # extracted SV-Box data – never in the public repo
export QDRANT_PATH=/srv/svagent/qdrant
export VOYAGE_API_KEY=…                       # server secret
uv run sv-knowledge build && uv run sv-knowledge index
```

`build` takes ~15 s, `index` ~3 min plus embedding; vectors are cached in
`var/embeddings.sqlite`, so later rebuilds only embed changed text (a catalogue
edit re-embeds ~15 texts). `GET /health` shows whether the SQLite build and the
Qdrant collection belong together.

## Ranking

1. **Filters before ranking**: source types, law tier (`scope`), insurer
   (specific **or** general content), region (Bundesland **or** nationwide).
   A filtered miss is an empty result, never a silently widened search.
2. **Two channels**: Voyage dense vectors (`input_type=query`) and German BM25.
   Query-only stop words drop chat filler and family words ("braucht",
   "machen", "Mutter") that otherwise match unrelated compounds
   ("Mutterschaft"); documents are not affected.
3. **Weighted reciprocal-rank fusion** in code (so each hit reports
   `match: keyword | semantic | hybrid`): semantic 1.0, keyword 0.6; source
   priors benefit 1.5, guide 1.15, law 1.0, fee schedule/EKO 0.8. A hit
   without a dense vector (specialist tier) counts its keyword rank fully,
   since keywords are its only channel.
4. **One hit per native unit** (best chunk wins); catalogue entries always
   open with their summary.
5. **Byte budget** (default 8 192 B): passages 700 → 450 → 250 → 120 chars,
   then fewer results (`truncated: true`); never an apparently empty success.

If Voyage fails, search continues with keywords (`mode: keyword`,
`degraded: true`, `partial: true`). If Qdrant fails: `search_unavailable`.

### Scenario check (live index, Voyage 4 large)

| Question | Top results |
| --- | --- |
| „Meine Mutter braucht Hilfe im Alltag, was muss ich machen?“ (Wien) | **Pflegegeld**, Frühe Hilfen, BPGG-Einstufung, **FSW Pflege und Betreuung**, **Hauskrankenpflege** |
| „Ich habe einen Entlassungsbrief bekommen – was muss ich jetzt erledigen?“ | **Medizinische Rehabilitation**, KrankenO ÖGK § 51/56 (Aufenthaltsbestätigung), § 58 |
| „Wer zahlt die Fahrt zur Bestrahlung?“ | **Fahrtkostenzuschuss**, § 46 Satzung ÖGK, SVS/BVAEB equivalents |
| „Rezeptgebühr zu teuer, wenig Pension“ | **Rezeptgebührenbefreiung**, guide S. 44–45 (Obergrenze), § 13 RRZ 2008 |
| „Ich möchte etwas für meine Gesundheit tun“ | guide (Bewegung, Ernährung), RFG 2020, **Vorsorgeuntersuchung**, § 154b ASVG |
| „Ich habe ein Kind …“ (Wien) | guide S. 74–75 (**Eltern-Kind-Pass**), Frühe Hilfen, Vereinscoaching |
| „Pflegegeld Anspruchsvoraussetzungen“ | Pflegegeld, guide, **§ 4 BPGG**, § 9 BPGG, RPGG § 28 |

This is a spot check; the full evaluation (53 cases, all passing) is in
[evaluation.md](evaluation.md).

## Benefit catalogue

`catalog/benefits.yaml`, 13 entries: Pflegegeld, medizinische Rehabilitation,
medizinische Hauskrankenpflege, FSW Pflege und Betreuung (Wien),
Rezeptgebührenbefreiung, Fahrtkostenzuschuss, Krankentransport,
Vorsorgeuntersuchung, Eltern-Kind-Pass, Frühe Hilfen, Gratis-Zahnspange, 1450,
Unterstützungsfonds.

Rules (enforced by `sv-knowledge build`, which fails otherwise):

- Every condition, amount and responsibility has a `basis` that resolves to an
  indexed legal unit (`{law, number}`), a PDF page (`{source, page}`) or a
  registered form (`{form, page}`).
- Facts not found in the provided sources go to `unknowns` and are never
  written as facts. Example: the 2026 Pflegegeld amounts are not in the data
  (§ 5 BPGG has only the base amounts), so `get_benefit` says so.
- `search_phrases` are typical user phrasings used only for retrieval.
- Plain German addressed to insured persons.

To add a benefit: add an entry, run `sv-knowledge build` (validates every
reference) and `sv-knowledge index`.

## Mapping from the current backend tools

| `backend/` (German) | Knowledge tool |
| --- | --- |
| `leistungen_suchen` | `search_knowledge` |
| `zustaendigkeit_finden` | `get_benefit` → `responsible` (+ `legal_basis`) |
| `antrag_vorbereiten` | `get_benefit` → `forms`, `required_documents`, `how_to_apply`; then `get_form` / `prefill_form` |
| `quellen_auflisten` | `list_sources` |
