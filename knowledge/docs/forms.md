# Forms (step 4)

The seven SV-Box forms are fillable AcroForm PDFs. The form tools describe them
and fill the applicant's parts from facts the user stated, following the
[contract](tool-contracts.md): `list_forms`, `get_form`, `prefill_form`.

| form_id | Form | Authority | Fields | Who fills |
| --- | --- | --- | --- | --- |
| `pva_pflegegeld` | Antrag auf Pflegegeld (BPGG) | PVA | 97 | applicant (+ representative) |
| `sv_reha_kur_antrag` | Antrag auf Rehabilitations-, Kur- bzw. Erholungsaufenthalt | SV-Träger | 91 | applicant p. 1, physician p. 2 |
| `reha_nach_unfall` | Anschlussheilverfahren / Reha nach Unfall | Krankenhaus | 59 | hospital only |
| `oegk_fahrtkostenzuschuss_wien` | Zuschuss zu Fahrtkosten (ÖGK Wien) | ÖGK | 13 | applicant (+ provider stamps) |
| `fsw_foerderung_leistungen` | FSW – Antrag auf Förderung von Leistungen | FSW | 122 | applicant (+ representative, contacts, witnesses) |
| `fsw_einrichtungswunsch` | FSW – Beilage Einrichtungswunsch | FSW | 13 | applicant |
| `fsw_wg_bedarfsmeldung` | FSW – Bedarfsmeldung Senior:innen-WG | FSW | 21 | applicant |

## Registry

`catalog/forms.yaml` lists the forms; `catalog/forms/<form_id>.yaml` curates
each one. `sv-knowledge build` merges the curation with the field inventory
read from the PDF (field type, on-states, printed option labels, maximum
length) and **fails** unless:

- every PDF field belongs to exactly one section (`fields`, `match` regex or
  remaining fields on `pages`);
- every override names an existing field, canonical key and option state.

Per section: `filled_by` (`applicant`, `physician`, `institution`) and
`subject` (`applicant`, `representative`, `insured`, `contact`, `other`).
Per field (optional): `key` (canonical data model), `compose` (template),
`map` / `yesno` (canonical value → PDF state), `labels`, `required`, `ask`,
`health`, `format` (`date`, `year`), `skip_values`, `continues_in`.

Resulting fill policy:

| Policy | When | Behaviour |
| --- | --- | --- |
| `auto` | applicant/representative field with `key` or `compose` | filled from stated canonical values |
| `confirm` | everything else in applicant sections, all `health` fields | only from an explicit statement for that field; derived values (e.g. today's date) are listed in `needs_confirmation` |
| `institution_only` | physician / institution sections | never filled; listed in `left_for_others` |
| `signature_only` | signature widgets | never filled |

Counts over all forms: 416 fields, 116 mapped to the shared data model,
102 institution-only, 3 signatures, 11 health-related.

### Shared data model

One set of canonical keys (`person.*`, `address.*`, `insurance.*`, `care.*`,
`bank.*`, `fsw.*`) fills every form. The model passes canonical values
(dates `YYYY-MM-DD`, also accepted as `TT.MM.JJJJ`; birth dates not in the future, `person.sex: female|male|diverse|not_stated`,
`person.marital_status: ledig|verheiratet|verwitwet|…`); rendering is done by
the server (`forms/values.py`):

- dates → `TT.MM.JJJJ`, enums → form wording ("weiblich", "verwitwet") or the
  PDF option state;
- compositions: `"{address.house_number}[/{address.stair}][/{address.door}]"`
  (`[...]` vanishes when a part is missing), names, full addresses, `{today}`;
- validation: SVNR check digit, IBAN mod-97, postal code, e-mail, phone,
  Pflegegeld level 1–7; invalid values are rejected and asked for again;
- long text continues in the follow-up line field (`Leiden` → `Leiden2`) at a
  word boundary; text that does not fit is rejected, never cut.

### Medical boundary in forms

Health questions (e.g. "Wegen welcher Leiden …", Demenz, psychische
Erkrankung, Medikamente on the Pflegegeld form) are `health_related`: they are
filled only from the user's own explicit statement for that field. A value
taken from a document (e.g. a diagnosis from a discharge letter) is rejected
with `not_applicable`. Physician parts (Reha/Kur page 2) and the whole
"Reha nach Unfall" form are never filled.

## Drafts and privacy

`prefill_form` stores drafts in `var/private.sqlite` (`SV_PRIVATE_DB`),
separate from the knowledge DB and the index, scoped to a session and deleted
after 24 h. Updating with `draft_id` merges new statements over the stored
ones (latest statement per field/key wins) and increments `revision`.

The session is supplied by the caller, never by the model:

```python
svc.call("prefill_form", args, session=backend_session_id)
```

Over HTTP the development router reads `X-Session-Id` (≥ 16 characters) and
offers `GET /v1/drafts/{draft_id or file_ref}/pdf`. **This header is not
authentication**; the backend must derive the session from its real sign-in.

Not yet: profile storage (`use_profile`) and document facts
(`origin: "document"`) follow in step 5; until then document values are
rejected with `evidence_not_found`.

## Example: Pflegegeld for a mother

Turn 1 (daughter fills in for her mother):

```json
{"form_id": "pva_pflegegeld", "representative_person_id": "self", "values": [
  {"key": "person.family_name", "value": "Berger", "origin": "user_stated"},
  {"key": "person.birth_date", "value": "1948-03-14", "origin": "user_stated"},
  {"key": "person.marital_status", "value": "verwitwet", "origin": "user_stated"},
  {"key": "person.given_name", "subject": "representative", "value": "Maria", "origin": "user_stated"},
  {"field_id": "Antrag Pflg", "value": "01", "origin": "user_stated"}]}
```

→ `status: incomplete`, `missing_required` with ready-made questions
("Wie lautet die 10-stellige Sozialversicherungsnummer? …", "Wegen welcher
Leiden …"), PDF draft already filled. Turn 2 adds the SVNR and the user's own
words for the care need → `ready_for_review`; the user prints, signs and sends
it to the PVA together with the listed attachments.
