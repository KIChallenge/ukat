from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from backend.usage import UsageSummary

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
    # Demo chat: without sprache the Lotse answers in the language of the message (see backend/language.py).
    sprache: Literal['de','en','uk','tr','bs','hr','sr','ar'] = 'de'
    leichte_sprache: Annotated[bool, Field(strict=True)] = False
    dokumente: list[Annotated[str, Field(pattern=r'^doc_[0-9a-f]{16}$')]] = Field(default_factory=list, max_length=5,
        description='IDs eigener hochgeladener Dokumente, die dieser Nachricht beigefügt sind (nur Demo-Chat mit Konto).')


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


class ExplainedModelAnswer(ModelAnswer):
    erklaerung: Annotated[str, StringConstraints(max_length=2000)]


class Explanation(BaseModel):
    text: str
    sprache: str
    leichte_sprache: bool
    hinweis: str = 'KI-Erklärung / AI explanation: freie Paraphrase, kein Originalzitat. Kann Fehler enthalten; maßgeblich sind die Originalquellen. May contain errors; consult the original sources.'


class ToolStep(BaseModel):
    tool_name: str | None
    status: str
    trefferzahl: int


class Clarification(BaseModel):
    """Planner question for quick-reply buttons; navigation only, never evidence."""
    frage: str
    warum: str = ''
    optionen: list[str]


class AnswerResponse(BaseModel):
    usage: UsageSummary = Field(default_factory=UsageSummary)
    status: str
    antwort: str
    quellen: list[AnswerSource]
    aussagen: list[AnswerClaim]
    modell: str | None = None
    erklaerung: Explanation | None = None
    modus: Literal['suche','agent','rueckfall'] = 'suche'
    ablauf: list[ToolStep] = Field(default_factory=list)
    abbruch: str | None = None
    # Demo chat only: status 'rueckfrage' carries one clarification with answer options;
    # vorschlaege are short follow-up questions for quick-reply buttons after an answer.
    rueckfrage: Clarification | None = None
    vorschlaege: list[str] = Field(default_factory=list)
    # Demo chat only: language of this answer's texts (explanation, clarification, fixed texts); quotes stay German.
    sprache: str = 'de'
    # Demo chat only: memory entries saved or forgotten during this turn ("Gedächtnis aktualisiert").
    gedaechtnis: dict | None = None
    # Demo chat only: PDF draft prepared in the chat (form_id, titel, draft_id, file_ref, vollstaendig, ausgefuellt, fehlend).
    formular: dict | None = None
    # Demo chat only: demo submission recorded this turn (metadata only; nothing is transmitted).
    gesendet: dict | None = None
    # Demo chat only: fixed route for complaints (Hausarzt → Facharzt, 1450, 144); not model text, not a source.
    wegweiser: str | None = None
    # Demo chat only: own uploaded documents explained in this answer (id, datei, art, datum); status 'dokument'.
    erklaerte_dokumente: list[dict] = Field(default_factory=list)
    hinweis: str = 'KI-generierte administrative Orientierung. Belegstellen werden technisch geprüft; fachliche Richtigkeit und Aktualität sind zusätzlich zu prüfen. Keine Diagnose oder Anspruchszusage.'
