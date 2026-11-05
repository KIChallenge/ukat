"""Shared tool runtime: errors, contract validation, text windows, byte budgets."""

from __future__ import annotations

import copy
import json
import unicodedata
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

HTTP_STATUS = {
    "invalid_arguments": 400, "not_found": 404, "search_unavailable": 503, "deadline_exceeded": 504,
    "result_budget_exceeded": 503, "extraction_pending": 409, "extraction_failed": 422,
    "unsupported_document": 415, "internal_error": 500,
}
RETRYABLE = {"search_unavailable", "deadline_exceeded", "extraction_pending"}


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message[:300]

    @property
    def retryable(self) -> bool:
        return self.code in RETRYABLE

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, "retryable": self.retryable}}


class Contract:
    """The machine-readable tool contract (single source of truth)."""

    def __init__(self, path: Path):
        self.schema = json.loads(path.read_text(encoding="utf-8"))
        self.tools = {t["name"]: t for t in self.schema["x-tools"]}
        self._registry = Registry().with_resource(self.schema["$id"], Resource.from_contents(self.schema))
        self._validators: dict[str, Draft202012Validator] = {}

    def validator(self, def_name: str) -> Draft202012Validator:
        if def_name not in self._validators:
            sub = {"$schema": self.schema["$schema"], "$ref": f"{self.schema['$id']}#/$defs/{def_name}"}
            self._validators[def_name] = Draft202012Validator(sub, registry=self._registry)
        return self._validators[def_name]

    def validate_request(self, tool: str, args: object) -> dict:
        if not isinstance(args, dict):
            raise ToolError("invalid_arguments", "arguments must be a JSON object")
        args = _normalize_strings(args)
        errors = sorted(self.validator(f"{tool}_request").iter_errors(args), key=lambda e: list(e.path))
        if errors:
            e = errors[0]
            where = "/".join(str(p) for p in e.path) or "request"
            raise ToolError("invalid_arguments", f"{where}: {e.message}")
        for key in ("query",):
            if isinstance(args.get(key), str) and len(args[key].encode("utf-8")) > 512:
                raise ToolError("invalid_arguments", f"{key}: at most 512 UTF-8 bytes")
        return args

    def response_errors(self, tool: str, result: dict) -> list[str]:
        name = "error" if "error" in result else f"{tool}_response"
        return [f"{'/'.join(map(str, e.path))}: {e.message}" for e in self.validator(name).iter_errors(result)]

    def openai_tools(self, names: list[str] | None = None) -> list[dict]:
        """Chat Completions function definitions with all $refs inlined."""
        out = []
        for name, t in self.tools.items():
            if names is not None and name not in names:
                continue
            params = _inline(self.schema, {"$ref": t["request"]})
            out.append({"type": "function", "function": {"name": name, "description": t["description"], "parameters": params}})
        return out


def _normalize_strings(value):
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value.strip())
    if isinstance(value, dict):
        return {k: _normalize_strings(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize_strings(v) for v in value]
    return value


def _inline(root: dict, node):
    if isinstance(node, dict):
        if "$ref" in node:
            target = root
            for part in node["$ref"].split("#/")[-1].split("/"):
                target = target[part]
            merged = {**copy.deepcopy(target), **{k: v for k, v in node.items() if k != "$ref"}}
            return _inline(root, merged)
        return {k: _inline(root, v) for k, v in node.items()
                if not k.startswith("x-") and k not in ("$schema", "if", "then", "else", "format", "examples")}
    if isinstance(node, list):
        return [_inline(root, v) for v in node]
    return node


@lru_cache(maxsize=4)
def load_contract(path: str) -> Contract:
    return Contract(Path(path))


def window(text: str, offset: int, limit: int) -> dict:
    """Contract text window: contiguous substring from `offset`, cut at a word boundary."""
    total = len(text)
    if offset > total:
        raise ToolError("invalid_arguments", f"offset {offset} is beyond the end ({total} characters)")
    end = min(total, offset + limit)
    if end < total and not text[end].isspace() and not text[end - 1].isspace():
        cut = text.rfind(" ", offset + limit // 2, end)
        if cut > offset:
            end = cut + 1
    content = text[offset:end]
    return {
        "content": content,
        "offset": offset,
        "next_offset": end if end < total else None,
        "total_chars": total,
        "content_complete": offset == 0 and end == total,
    }


def encoded_size(obj: dict) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
