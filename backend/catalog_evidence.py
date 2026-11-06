"""Public form catalogue descriptions, never legal text or filled-in values."""
from copy import deepcopy

from backend.models import EvidenceHit

MAX_EXCERPT_CHARS = 6000


def catalog_evidence(name, arguments, payload) -> list[EvidenceHit]:
    if name == 'get_form':
        if (payload.get('view') != 'summary' or not isinstance(payload.get('purpose'), str)
                or not payload['purpose'].strip()):
            return []
        cards = [payload]
    elif name == 'list_forms':
        cards = payload.get('forms', [])
    else:
        return []

    hits = []
    for card in cards:
        title = card.get('title')
        form_id = arguments.get('form_id') if name == 'get_form' else card.get('form_id')
        if not isinstance(title, str) or not title.strip() or not isinstance(form_id, str) or not form_id.strip():
            continue
        # Keep the title and its authority/region together. Do not cut off a
        # qualifier to satisfy the budget, even when metadata is unusually long.
        context = ['Formular: ' + title]
        for field, label in (('authority', 'Stelle'), ('region', 'Region')):
            value = card.get(field)
            if isinstance(value, str) and value.strip():
                context.append(label + ': ' + value)
        excerpt = '\n'.join(context)
        if len(excerpt) > MAX_EXCERPT_CHARS:
            continue

        if name == 'get_form':
            optional = [('Zweck', card['purpose'])]
            optional.extend(('Beilage', attachment) for attachment in card.get('attachments', []))
            submission = card.get('submission', {})
            optional.extend((label, submission.get(field)) for field, label in (
                ('notes', 'Einreichhinweis'), ('address', 'Einreichadresse')))
            for label, value in optional:
                # A multiline value is one indivisible unit: its conditions
                # may be at the end or on a following line.
                if isinstance(value, str) and value.strip():
                    unit = '\n' + label + ': ' + value
                    if len(excerpt) + len(unit) <= MAX_EXCERPT_CHARS:
                        excerpt += unit
            read_arguments = deepcopy(arguments)
        else:
            # Card purposes may already be sliced mid-condition by the library.
            # Use full details only after get_form(summary) has been read.
            read_arguments = {'form_id': form_id, 'view': 'summary'}
        hits.append(EvidenceHit(title=title, excerpt=excerpt,
            citation='Formularkatalog: ' + title, read={'tool': 'get_form', 'args': read_arguments}))
    return hits


AUTHORITIES = {'pva': 'Pensionsversicherungsanstalt (PVA)', 'svs': 'Sozialversicherungsanstalt der Selbständigen (SVS)',
               'bvaeb': 'Versicherungsanstalt öffentlich Bediensteter, Eisenbahnen und Bergbau (BVAEB)',
               'oegk': 'Österreichische Gesundheitskasse (ÖGK)', 'auva': 'Allgemeine Unfallversicherungsanstalt (AUVA)',
               'fsw': 'Fonds Soziales Wien (FSW)', 'krankenanstalt': 'Krankenanstalt', 'aerztin_arzt': 'Ärztin bzw. Arzt'}


def benefit_evidence(arguments, payload) -> list[EvidenceHit]:
    """One curated benefit card as quotable catalogue text.

    The whole entry (summary, conditions, responsible authority, how to apply,
    required documents, open points) is one excerpt, so a question such as
    "Welche Unterlagen brauche ich?" can be answered from the catalogue. The
    citation names the catalogue, never the legal basis behind an entry; legal
    text must still be read separately before it is quoted as law.
    """
    name = payload.get('name')
    if not isinstance(name, str) or not name.strip():
        return []

    def texts(field, key=None):
        items = payload.get(field) or []
        values = [i.get(key) if key and isinstance(i, dict) else i for i in items] if isinstance(items, list) else []
        return [v.strip() for v in values if isinstance(v, str) and v.strip()]

    lines = ['Leistung: ' + name]
    summary = payload.get('summary')
    if isinstance(summary, str) and summary.strip():
        lines.append('Kurzbeschreibung: ' + summary.strip())
    lines += ['Voraussetzung: ' + t for t in texts('key_conditions', 'text')]
    for entry in payload.get('responsible') or []:
        if isinstance(entry, dict) and isinstance(entry.get('authority'), str):
            stelle = AUTHORITIES.get(entry['authority'], entry['authority'])
            when = entry.get('applies_when')
            lines.append('Zuständig: ' + stelle + (' – ' + when.strip() if isinstance(when, str) and when.strip() else ''))
    lines += ['So beantragen: ' + t for t in texts('how_to_apply')]
    lines += ['Benötigte Unterlagen: ' + t for t in texts('required_documents')]
    lines += ['Noch offen laut Katalog: ' + t for t in texts('unknowns')]
    if len(lines) == 1:
        return []
    # Whole lines only: never cut a condition in the middle.
    excerpt = lines[0]
    for line in lines[1:]:
        if len(excerpt) + 1 + len(line) > MAX_EXCERPT_CHARS:
            break
        excerpt += '\n' + line
    return [EvidenceHit(title=name, excerpt=excerpt, citation='Leistungskatalog: ' + name,
                        read={'tool': 'get_benefit', 'args': deepcopy(arguments)})]


BOXES = {'green': 'Grüner Bereich', 'yellow': 'Gelber Bereich'}
APPROVALS = {'none_required': 'Bewilligung: nicht erforderlich',
             'prior_approval': 'Bewilligung: vorab erforderlich (RE1)',
             'subsequent_control': 'Bewilligung: nachfolgende Kontrolle (RE2)'}


def medication_evidence(payload) -> list[EvidenceHit]:
    """EKO reimbursement facts per pack (box, approval, restrictions).

    Administrative reimbursement status only, never dosing or therapy advice.
    The citation matches EKO search hits ("Erstattungskodex: <name>").
    """
    items = payload.get('items')
    if not isinstance(items, list):
        return []
    hits = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name, number = item.get('name'), item.get('pharma_nr')
        if not isinstance(name, str) or not name.strip() or not isinstance(number, str) or not number:
            continue
        pack = item.get('pack_size')
        lines = [name + (f' ({pack})' if isinstance(pack, str) and pack.strip() else '') + ' – '
                 + BOXES.get(item.get('box'), 'Bereich unbekannt')]
        lines.append(APPROVALS.get(item.get('approval'), 'Bewilligung: laut EKO-Daten nicht eindeutig'))
        for restriction in item.get('restrictions') or []:
            if isinstance(restriction, dict) and isinstance(restriction.get('text'), str):
                code = restriction.get('code')
                lines.append(f'Einschränkung ({code}): ' if isinstance(code, str) and code else 'Einschränkung: ')
                lines[-1] += restriction['text'].strip()
        if isinstance(item.get('as_of'), str) and item['as_of']:
            lines.append('EKO-Stand: ' + item['as_of'])
        excerpt = lines[0]
        for line in lines[1:]:
            if len(excerpt) + 1 + len(line) > MAX_EXCERPT_CHARS:
                break
            excerpt += '\n' + line
        hits.append(EvidenceHit(title='Erstattungskodex (EKO)', excerpt=excerpt,
                                citation='Erstattungskodex: ' + name,
                                read={'tool': 'lookup_medication', 'args': {'pharma_nr': number}}))
    return hits
