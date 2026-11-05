"""HTTP surface: `POST /v1/tools/{name}` with the contract request/response bodies.

Mount into an existing FastAPI app (the backend):

    from sv_knowledge.api import create_router
    app.include_router(create_router(service), prefix="/api")

or run standalone for development: `sv-knowledge serve`.
"""

from __future__ import annotations

from fastapi import APIRouter, Body, FastAPI
from fastapi.responses import JSONResponse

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
    def call_tool(name: str, body: dict = Body(default_factory=dict)):  # noqa: B008
        result = service.call(name, body)
        if "error" in result:
            return JSONResponse(result, status_code=HTTP_STATUS.get(result["error"]["code"], 500))
        return result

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
