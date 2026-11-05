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
