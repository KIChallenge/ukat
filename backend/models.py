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


class SituationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lebenssituation: SearchText


class ApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anliegen: SearchText


class InventoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 50
    offset: Annotated[int, Field(ge=0, strict=True)] = 0


class Carrier(BaseModel):
    name: str
    beleg: SearchHit


class AuthorityResponse(BaseModel):
    traeger: list[Carrier]
    quellen: list[SearchHit]
    offene_punkte: list[str]
    hinweis: str = "Belegte Nennungen im Bestand; die individuelle Zuständigkeit ist damit nicht verbindlich festgestellt."


class ApplicationResponse(BaseModel):
    formulare: list[SearchHit]
    unterlagen: list[SearchHit]
    stellen: list[Carrier]
    quellen: list[SearchHit]
    offene_punkte: list[str]
    hinweis: str = "Checkliste zur Vorbereitung, keine Einreichung und keine Anspruchszusage. Keine personenbezogenen Felder werden ausgefüllt."


class InventoryEntry(BaseModel):
    document_id: str
    title: str
    filename: str
    sha256: str
    seiten_indexiert: int
    datenstand: str | None
    importiert_am: str | None


class InventoryResponse(BaseModel):
    gesamt: int
    quellen: list[InventoryEntry]
    limit: int
    offset: int
    hinweis: str = "Datenstand bezeichnet den angegebenen Quellenstand, nicht den Importzeitpunkt. Null bedeutet: nicht erfasst."


class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    frage: SearchText = Field(description='Administrative Frage ohne personenbezogene Daten. Für die Challenge nur synthetische Situationen verwenden.')


class EvidenceHit(BaseModel):
    title: str
    excerpt: str
    citation: str
    read: dict


class AnswerSource(EvidenceHit):
    id: str


class AnswerClaim(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str
    quellen_id: str
    beleg: str


class ModelAnswer(BaseModel):
    model_config = ConfigDict(extra='forbid')
    weiss_ich_nicht: bool
    aussagen: list[AnswerClaim]


class AnswerResponse(BaseModel):
    status: str
    antwort: str
    quellen: list[AnswerSource]
    aussagen: list[AnswerClaim]
    modell: str | None = None
    hinweis: str = 'KI-generierte administrative Orientierung. Belegstellen werden technisch geprüft; fachliche Richtigkeit und Aktualität sind zusätzlich zu prüfen. Keine Diagnose oder Anspruchszusage.'
