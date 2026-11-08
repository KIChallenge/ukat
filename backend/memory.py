"""Per-user memory API: list with AI summary, AI-driven edit via tools, delete all.

The user is identified by the frontend account id in the `X-SV-Nutzer` header
(URL-encoded). Memories are shared across all chats of that user.
"""
import json
import logging
from pathlib import Path
import sqlite3
from urllib.parse import unquote

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from backend.memory_store import MemoryStore, valid_user
from backend.usage import UsageMeter

USER_HEADER = 'x-sv-nutzer'
HEADERS = {'Cache-Control': 'no-store'}
MAX_EDIT_ROUNDS = 4
MAX_EDIT_CALLS = 12

EDIT_TOOLS = [
    {'type': 'function', 'function': {
        'name': 'add_memory', 'description': 'Speichert eine neue kurze Tatsache über die Person.',
        'parameters': {'type': 'object', 'properties': {'text': {'type': 'string'}},
                       'required': ['text'], 'additionalProperties': False}}},
    {'type': 'function', 'function': {
        'name': 'update_memory', 'description': 'Ersetzt den Text eines vorhandenen Eintrags.',
        'parameters': {'type': 'object', 'properties': {'id': {'type': 'integer'}, 'text': {'type': 'string'}},
                       'required': ['id', 'text'], 'additionalProperties': False}}},
    {'type': 'function', 'function': {
        'name': 'delete_memory', 'description': 'Löscht einen vorhandenen Eintrag.',
        'parameters': {'type': 'object', 'properties': {'id': {'type': 'integer'}},
                       'required': ['id'], 'additionalProperties': False}}},
]

EDIT_SYSTEM = (
    'Du verwaltest das Gedächtnis des österreichischen Sozialversicherungs-Lotsen über eine Person. '
    'Das Gedächtnis besteht aus kurzen Einträgen in der dritten Person ohne Anrede, zum Beispiel '
    '„Wohnt in Graz“ oder „Mutter Anna bezieht Pflegegeld Stufe 3“. Setze die Anweisung der Person mit den '
    'Werkzeugen add_memory, update_memory und delete_memory um. Ändert sich eine Angabe, aktualisiere den '
    'passenden Eintrag statt einen widersprüchlichen neuen anzulegen. Ein Eintrag enthält genau eine Tatsache. '
    'Wenn alles erledigt ist, antworte ohne Werkzeugaufruf mit einem kurzen Satz in Sie-Form, was du geändert hast. '
    'Ist nichts zu ändern, sage das kurz.')

SUMMARY_SYSTEM = (
    'Fasse zusammen, was der Sozialversicherungs-Lotse über die Person weiß. Schreibe 1 bis 4 kurze Sätze '
    'in Sie-Form („Sie wohnen in …“), als Fließtext ohne Liste und ohne Einleitung. Nenne jede Angabe nur '
    'einmal, ohne Wiederholungen. Verwende nur die Einträge, erfinde nichts.')


def user_from(request: Request, *, required=True) -> str | None:
    raw = request.headers.get(USER_HEADER, '')
    try:
        user = unquote(raw, errors='strict').strip()
    except UnicodeDecodeError:
        user = ''
    if not valid_user(user):
        if required:
            raise HTTPException(400, 'Kein angemeldetes Konto für das Gedächtnis.')
        return None
    return user


def format_for_prompt(entries) -> list[dict]:
    return [{'id': e['id'], 'text': e['text']} for e in entries]


async def summarize(assistant, entries, meter=None) -> str | None:
    if not entries:
        return None
    body = {'model': assistant.settings.openai_model,
            'messages': [{'role': 'system', 'content': SUMMARY_SYSTEM},
                         {'role': 'user', 'content': json.dumps(
                             {'eintraege': [e['text'] for e in entries]}, ensure_ascii=False)}],
            'max_completion_tokens': 600, 'reasoning_effort': 'low', 'store': False}
    choice = await assistant.complete(body, meter)
    text = (choice.get('message', {}).get('content') or '').strip()
    return text[:1500] or None


async def edit_with_tools(assistant, store: MemoryStore, user: str, instruction: str, meter=None) -> dict:
    """Small tool loop: the model applies the user's instruction to the stored entries."""
    changes = {'gemerkt': [], 'geaendert': [], 'vergessen': []}
    messages = [{'role': 'system', 'content': EDIT_SYSTEM},
                {'role': 'user', 'content': json.dumps(
                    {'gedaechtnis': format_for_prompt(store.list(user)), 'anweisung': instruction},
                    ensure_ascii=False)}]
    calls = 0
    reply = ''
    for _ in range(MAX_EDIT_ROUNDS):
        choice = await assistant.complete({
            'model': assistant.settings.openai_model, 'messages': messages, 'tools': EDIT_TOOLS,
            'tool_choice': 'auto', 'parallel_tool_calls': True, 'max_completion_tokens': 1200,
            'reasoning_effort': 'low', 'store': False}, meter)
        message = choice.get('message') or {}
        tool_calls = message.get('tool_calls') or []
        if not tool_calls:
            reply = (message.get('content') or '').strip()
            break
        messages.append({'role': 'assistant', 'content': None, 'tool_calls': tool_calls})
        for call in tool_calls:
            calls += 1
            result = {'ok': False}
            try:
                name = call['function']['name']
                args = json.loads(call['function']['arguments'] or '{}')
                if calls > MAX_EDIT_CALLS:
                    result = {'ok': False, 'error': 'Zu viele Änderungen.'}
                elif name == 'add_memory':
                    added = store.add(user, args.get('text', ''), 'manuell')
                    if added:
                        changes['gemerkt'].append(added['text'])
                    result = {'ok': bool(added), 'eintrag': added}
                elif name == 'update_memory':
                    updated = store.update(user, int(args['id']), args.get('text', ''))
                    if updated:
                        changes['geaendert'].append(updated['text'])
                    result = {'ok': bool(updated), 'eintrag': updated}
                elif name == 'delete_memory':
                    before = {e['id']: e['text'] for e in store.list(user)}
                    memory_id = int(args['id'])
                    deleted = store.delete(user, memory_id)
                    if deleted:
                        changes['vergessen'].append(before.get(memory_id, ''))
                    result = {'ok': deleted}
            except (KeyError, TypeError, ValueError):
                result = {'ok': False, 'error': 'Ungültiger Aufruf.'}
            messages.append({'role': 'tool', 'tool_call_id': call.get('id', ''),
                             'content': json.dumps(result, ensure_ascii=False)})
    if not reply:
        reply = 'Das Gedächtnis wurde aktualisiert.' if any(changes.values()) else 'Es wurde nichts geändert.'
    return {'antwort': reply, 'aenderungen': changes}


class MemoryAPI:
    def __init__(self, settings, assistant, telemetry):
        self.settings, self.assistant, self.telemetry = settings, assistant, telemetry
        self._store = None

    @property
    def store(self) -> MemoryStore:
        if self._store is None:
            try:
                self._store = MemoryStore(self.settings.demo_db)
            except (OSError, sqlite3.Error) as exc:
                # Visible state instead of a silently empty memory (presentation, 6 Nov).
                logging.getLogger(__name__).error('Memory database unavailable: %s', type(exc).__name__)
                raise HTTPException(503, 'Das Gedächtnis ist gerade nicht erreichbar.') from None
        return self._store

    def status(self) -> dict:
        """For /health: is the store usable, and does it live on a path that survives a redeploy?"""
        path = Path(self.settings.demo_db)
        try:
            self.store
            ready = True
        except HTTPException:
            ready = False
        return {'memory_ready': ready, 'memory_path_absolute': path.is_absolute()}

    def close(self):
        if self._store is not None:
            self._store.close()

    def origin(self, request, *, required):
        origin = request.headers.get('origin')
        if (required and not origin) or (origin and origin not in self.settings.cors_origins):
            raise HTTPException(403, 'Gedächtnis nur von der freigegebenen Oberfläche ändern.')

    async def overview(self, user: str) -> dict:
        entries = self.store.list(user)
        summary = self.store.summary(user)
        if entries and summary is None:
            version = self.store.version(user)
            meter = UsageMeter()
            try:
                summary = await summarize(self.assistant, entries, meter)
            except Exception as exc:  # quota, timeout, missing key: entries stay visible
                logging.getLogger(__name__).warning('Memory summary failed: %s', type(exc).__name__)
                summary = None
            finally:
                self._record(meter)
            if summary:
                self.store.save_summary(user, summary, version)
        return {'eintraege': entries, 'zusammenfassung': summary if entries else None}

    def _record(self, meter):
        try:
            self.telemetry.record_usage(self.assistant.settings.openai_model, meter.summary(), 'gedaechtnis')
        except Exception:
            logging.getLogger(__name__).warning('Anonymous usage telemetry is unavailable.')

    def register(self, app):
        @app.get('/api/v1/memory')
        async def memory_overview(request: Request):
            self.origin(request, required=False)
            return JSONResponse(await self.overview(user_from(request)), headers=HEADERS)

        @app.post('/api/v1/memory/edit')
        async def memory_edit(request: Request):
            self.origin(request, required=True)
            user = user_from(request)
            try:
                data = await request.json()
            except (ValueError, UnicodeError):
                data = None
            instruction = data.get('anweisung') if isinstance(data, dict) else None
            if not isinstance(instruction, str) or not 1 <= len(instruction.strip()) <= 1000:
                raise HTTPException(400, 'Bitte beschreiben Sie, was geändert werden soll.')
            meter = UsageMeter()
            try:
                result = await edit_with_tools(self.assistant, self.store, user, instruction.strip(), meter)
            finally:
                self._record(meter)
            return JSONResponse({**result, **await self.overview(user)}, headers=HEADERS)

        @app.delete('/api/v1/memory/{memory_id}')
        async def memory_forget_one(memory_id: int, request: Request):
            """The cross next to one entry: delete exactly this fact (data protection), no model call."""
            self.origin(request, required=True)
            user = user_from(request)
            if not self.store.delete(user, memory_id):
                raise HTTPException(404, 'Diesen Eintrag gibt es nicht (mehr).')
            return JSONResponse(await self.overview(user), headers=HEADERS)

        @app.delete('/api/v1/memory')
        async def memory_clear(request: Request):
            self.origin(request, required=True)
            return JSONResponse({'geloescht': self.store.clear(user_from(request))}, headers=HEADERS)
