"""HTTP surface: `POST /v1/tools/{name}` with the contract request/response bodies.

Mount into an existing FastAPI app (the backend):

    from sv_knowledge.api import create_router
    app.include_router(create_router(service), prefix="/api")

or run standalone for development: `sv-knowledge serve`.
"""

from __future__ import annotations

from fastapi import APIRouter, Body, FastAPI, File, Form, Header, UploadFile
from fastapi.responses import JSONResponse, Response

from .tools import KnowledgeService
from .tools.core import HTTP_STATUS


def create_router(service: KnowledgeService) -> APIRouter:
    router = APIRouter(tags=["knowledge"])

    @router.get("/v1/tools")
    def list_tools() -> dict:
        return {"tools": [{"name": n, "description": service.contract.tools[n]["description"],
                           "privacy": service.contract.tools[n]["privacy"]} for n in service.tool_names()]}

    @router.get("/v1/tools/openai")
    def openai_tools() -> list:
        """Function definitions for OpenAI-compatible chat completions (Azure)."""
        return service.openai_tools()

    @router.post("/v1/tools/{name}")
    def call_tool(name: str, body: dict = Body(default_factory=dict),  # noqa: B008
                  x_session_id: str | None = Header(default=None)):
        # Demo session handling: the backend must replace X-Session-Id with its real authentication.
        session = x_session_id if x_session_id and len(x_session_id) >= 16 else None
        result = service.call(name, body, session=session)
        if "error" in result:
            return JSONResponse(result, status_code=HTTP_STATUS.get(result["error"]["code"], 500))
        return result

    def _session(x_session_id: str | None) -> str | None:
        # Demo session handling: the backend must replace X-Session-Id with its real authentication.
        return x_session_id if x_session_id and len(x_session_id) >= 16 else None

    @router.post("/v1/documents")
    async def upload_document(file: UploadFile = File(...), person_id: str | None = Form(default=None),  # noqa: B008
                              x_session_id: str | None = Header(default=None)):
        """Upload an ELGA finding / discharge letter (PDF, JPEG, PNG); processed immediately."""
        session = _session(x_session_id)
        if not session:
            return JSONResponse({"error": {"code": "invalid_arguments", "message": "A session is required.",
                                           "retryable": False}}, status_code=400)
        data = await file.read()
        result = service.upload_document(session, file.filename or "dokument", file.content_type or "", data, person_id)
        if "error" in result:
            return JSONResponse(result, status_code=HTTP_STATUS.get(result["error"]["code"], 500))
        return result

    @router.delete("/v1/session")
    def delete_session(x_session_id: str | None = Header(default=None)):
        """Delete every private record (documents, profile, drafts) of this session."""
        session = _session(x_session_id)
        if not session:
            return JSONResponse({"error": {"code": "invalid_arguments", "message": "A session is required.",
                                           "retryable": False}}, status_code=400)
        return {"deleted": service.private.delete_session(session)}

    @router.get("/v1/drafts/{ref}/pdf")
    def download_draft(ref: str, x_session_id: str | None = Header(default=None)):
        found = service.private.get_pdf(x_session_id, ref) if x_session_id and len(x_session_id) >= 16 else None
        if found is None:
            return JSONResponse({"error": {"code": "not_found", "message": "Unknown draft.", "retryable": False}}, status_code=404)
        filename, data = found
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})

    return router


def create_app(service: KnowledgeService | None = None) -> FastAPI:
    service = service or KnowledgeService.from_env()
    app = FastAPI(title="SV-Lotse knowledge tools", version="1")
    app.include_router(create_router(service))

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "build_id": service.meta.get("build_id"), "index_build": service.index_build_id,
                "dense": service.dense_available, "indexed": dict(service.indexed)}

    return app
