# Knowledge base (step 2)

Ingestion of the public sources into SQLite (full texts, structured EKO data)
and Qdrant (hybrid retrieval). The tools on top of it are described in
[tools.md](tools.md); the contract is [tool-contracts.md](tool-contracts.md).
The curated benefit catalogue (`catalog/`) is validated and indexed by the same
build (source type `benefit`).

## Run

```sh
cd knowledge
cp .env.example .env            # set VOYAGE_API_KEY for dense vectors
docker compose up -d qdrant     # Qdrant 1.18.2 on localhost:6343 (or QDRANT_PATH for embedded mode)
uv run sv-knowledge build       # data → var/knowledge.sqlite        (~15 s)
uv run sv-knowledge index       # chunks → Qdrant alias sv_knowledge (~3 min + embedding)
uv run sv-knowledge stats
uv run sv-knowledge probe "Rezeptgebührenbefreiung beantragen" --tiers core
uv run pytest
```

`SV_DATA_DIR` points to the directory with the extracted challenge folders
(`Rechtstexte/`, `Leistungskataloge/`, `Medikamenten Erstattungskodex/` …;
default `../../data`). The data is not part of the repository.

## Sources and native read units

| Source | Parser | Unit (`unit_key`) | Count |
| --- | --- | --- | --- |
| SozDok XML (`Rechtstexte`) | `sources/laws.py` | one legal unit `law:{law_id}:{PARA|ART|ANL|ANH|ZIFF|OTHER}:{number}` | 812 laws, 14 244 units |
| ÖGK Serviceratgeber 2026 | `sources/pdfs.py` (column layout) | one PDF page `page:oegk_serviceratgeber_2026:{n}` | 59 pages (spreads) |
| Honorarordnung Steiermark, Zahnärzte 2026 | `sources/pdfs.py` (row layout) | one PDF page | 147 + 48 pages |
| Erstattungskodex | `sources/eko.py` | `medications` table (6 985 rows); searchable `eko:{pharma_nr}` units per product group with rule/indication text | 2 023 units |

Facts about the data that the parsers rely on:

- The SozDok export holds exactly **one version per legal unit** (the one in
  force); nothing has to be filtered by date. `in_force_from` is the `ikra`
  attribute, `published_in` the BGBl reference.
- List numbers (`<symbol>`) and section signs (`<gldsym>`) are separate
  elements directly followed by text; the parser inserts the space.
- 20 610 explicit cross-references (`rvolink`) are stored in `refs`; 19 243
  resolve to an indexed unit (the rest point to laws outside the export).
- The service guide is laid out as **two-page spreads with up to four columns**.
  Reading order is restored per half and column; printed page numbers come from
  the running header (`printed_pages: "48–49"`); photo credits, page numbers and
  soft hyphens are removed and blocks split mid-sentence are re-joined.
- EKO `medikament.txt` is fixed-width ISO-8859-1; column positions are
  documented in `sources/eko.py`. Prices are euro cents (KVP). Specialist
  groups can be run together (`KNP` → K, N, P). `DSX` is not explained by the
  legend and stays an unknown code. Three further columns have no documented
  meaning and are kept only in `raw`.
- `atccode.txt` has no separator between code and name; codes are split by ATC
  level structure (1/3/4/5/7 characters).

## Tiers (nothing is deleted)

`classify.py` assigns every law a tier with a reason; `var/law-tiers.tsv` lists
all 812 for review.

| Tier | Laws | Units | Searched | Examples |
| --- | --- | --- | --- | --- |
| core | 43 | 3 954 | always | ASVG, GSVG, BSVG, B-KUVG, BPGG + guidelines, FLAG, KBGG, current Satzungen/Krankenordnungen of ÖGK/SVS/BVAEB/AUVA, RRK 2021, RRZ 2008, RBZRehab, RVU, RUF 2020, current-year values |
| context | 132 | 2 391 | `scope: extended` | EU coordination 883/2004, E-MVB, ASGG, VO-EKO, RöV 2024, COVID rules, Rehabilitationsplan |
| specialist | 637 | 7 899 | `scope: all` | bilateral agreements, staff/governance/accounting rules, amending acts, superseded GKK/VAEB statutes |

Explicit lists (`CORE_LAWS`, `CONTEXT_LAWS`) override the document-type rules.
Insurer tags: GSVG/BSVG/SVS-* → `svs`, B-KUVG/BVAEB → `bvaeb`, ÖGK/GKK texts →
`oegk`, everything else `[]` (applies to all). Region tags come from Bundesland
markers in the law ID (e.g. `GO-LSA_OEGK_W` → `wien`); default `at`.

## Chunks

`chunking.py` splits each searchable unit along its own block structure
(paragraphs, list items, table rows): target 1 200, maximum 2 000 characters;
oversized blocks are split at sentence ends. Chunks never cross units and are
exact substrings of the unit text (`start`/`end` = contract `offset`), so a hit
maps directly to a reader window. Embedding/BM25 input is
`"{title} – {citation} – {heading}\n{chunk}"`.

Not searchable (but stored and readable): tables of contents (`INH`) and units
with fewer than 40 characters.

| Source | Chunks |
| --- | --- |
| law core / context / specialist | 7 290 / 4 933 / 12 685 |
| EKO | 2 078 |
| fee schedules | 382 |
| guide | 191 |
| benefit catalogue | 17 |
| **total** | **27 576** |

## Retrieval index

One Qdrant collection per build and embedding profile,
`sv_knowledge__{model}-{dim}__{build_id}`, behind the alias `sv_knowledge`.
The alias switches only after every point is upserted; the previous
collection is kept for rollback.

- `bm25` sparse vector: German analyzer (`sparse.py`) — lower-case, umlaut
  folding, Snowball stemming, German stop words, and compound splitting
  against the corpus vocabulary (25 674 words occurring ≥ 3×):
  "Rezeptgebührenbefreiung" → *rezeptgebühr*, *befreiung*. BM25 TF weights are
  computed client-side, IDF by Qdrant (`modifier: idf`).
- `dense` vector: Voyage (`voyage-4-large`, 1 024 dims, `input_type=document`)
  for law tiers core + context and all non-law sources (14 874 chunks).
  Specialist chunks are sparse-only by default (`--dense-tiers` changes that).
  Vectors are cached in `var/embeddings.sqlite` per profile, so rebuilds only
  embed changed text. Without `VOYAGE_API_KEY` the index is sparse-only and
  search reports `mode: keyword`.
- Payload (filterable, indexed): `source_type`, `source_id`, `tier`, `region`,
  `insurers`, `unit_key`; plus `start`/`end`/`has_dense`. Text is resolved from
  SQLite after retrieval, not stored in Qdrant.

Only public sources are indexed or sent to Voyage. Personal documents never
enter this pipeline.

## Known limits

- Colloquial questions ("Mama braucht Hilfe im Alltag") need dense vectors and
  the curated benefit catalogue; keyword search alone does not find Pflegegeld.
- Fee-schedule tables are row-ordered text, good for search, not for exact
  tariff lookups.
- The run-together EKO code `DSX` and three EKO columns are unexplained in the
  provided legend.
