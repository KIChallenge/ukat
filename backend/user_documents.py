"""The signed-in user's own documents (attach in the chat, list under "Meine Dokumente").

Like the memory API, the account is identified by the `X-SV-Nutzer` header and
writes must come from the approved frontend origin. Documents are kept per
account without expiry (prototype); every read and search is scoped to it.
"""
import re

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.memory import user_from
from backend.runtime import LibraryRuntime, RuntimeUnavailable

HEADERS = {'Cache-Control': 'no-store'}
MAX_BYTES = 15 * 1024 * 1024
DOCUMENT_ID = re.compile(r'^doc_[0-9a-f]{16}$')
STATUS = {'invalid_arguments': 400, 'not_found': 404, 'unsupported_document': 415}


class UserDocumentsAPI:
    def __init__(self, settings, executor):
        self.settings, self.executor = settings, executor

    def available(self):
        if not isinstance(self.executor, LibraryRuntime):
            raise HTTPException(503, 'Dokumente sind derzeit nicht verfügbar.')
        return self.executor

    def origin(self, request):
        origin = request.headers.get('origin')
        if not origin or origin not in self.settings.cors_origins:
            raise HTTPException(403, 'Dokumente nur von der freigegebenen Oberfläche hochladen.')

    async def run(self, operation, *args):
        runtime = self.available()
        try:
            payload = await run_in_threadpool(getattr(runtime, operation), *args)
        except RuntimeUnavailable:
            raise HTTPException(503, 'Dokumente sind derzeit nicht verfügbar.') from None
        if isinstance(payload, dict) and 'error' in payload:
            code = payload['error'].get('code', 'internal_error')
            raise HTTPException(STATUS.get(code, 500), payload['error'].get('message', 'Fehler.'))
        return payload

    async def context(self, user, attached, query):
        """Document context for one chat turn; never fails the turn."""
        if not user or not isinstance(self.executor, LibraryRuntime):
            return None
        try:
            result = await run_in_threadpool(self.executor.user_document_context, user, attached, query)
        except Exception:
            return None
        if not isinstance(result, dict) or 'error' in result or not result.get('uebersicht'):
            return None
        return result

    async def text(self, user, document_id):
        """Redacted page text of one own document for an explanation, or None."""
        if not user or not isinstance(self.executor, LibraryRuntime):
            return None
        try:
            result = await run_in_threadpool(self.executor.user_document_text, user, document_id)
        except Exception:
            return None
        return result if isinstance(result, dict) and 'error' not in result else None

    async def link(self, session, user):
        if user and session and isinstance(self.executor, LibraryRuntime):
            try:
                await run_in_threadpool(self.executor.link_session_user, session, user)
            except Exception:
                pass

    def register(self, app):
        @app.get('/api/v1/documents/mine')
        async def my_documents(request: Request):
            return JSONResponse(await self.run('user_documents', user_from(request)), headers=HEADERS)

        @app.post('/api/v1/documents/mine')
        async def upload_my_document(request: Request):
            self.origin(request)
            user = user_from(request)
            try:
                async with request.form(max_files=1, max_fields=0) as form:
                    file = form.get('file')
                    if set(form) != {'file'} or not isinstance(file, UploadFile):
                        raise ValueError()
                    data = await file.read(MAX_BYTES + 1)
                    filename, mime = file.filename or 'Dokument', file.content_type or ''
            except (ValueError, UnicodeError, StarletteHTTPException):
                raise HTTPException(400, 'Bitte genau eine Datei hochladen.') from None
            if len(data) > MAX_BYTES:
                raise HTTPException(413, 'Die Datei ist größer als 15 MiB.')
            result = await self.run('upload_user_document', user, filename, mime, data)
            return JSONResponse(result, headers=HEADERS)
