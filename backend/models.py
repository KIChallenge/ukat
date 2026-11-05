from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
SearchLimit = Annotated[int, Field(ge=1, le=10, strict=True)]


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: SearchText
    limit: SearchLimit = 5


class Source(BaseModel):
    document_id: str
    filename: str
    sha256: str
    page: int


class SearchHit(BaseModel):
    title: str
    excerpt: str
    source: Source


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]
    notice: str = (
        "Originalauszüge aus den importierten Unterlagen. Die Suche ist keine "
        "Anspruchsprüfung und keine medizinische Beratung. Quellen können unvollständig sein."
    )
