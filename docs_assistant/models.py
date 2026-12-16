from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QueryRequest(InputModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]


class UrlRequest(InputModel):
    url: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)
    ]


class FeedbackRequest(InputModel):
    answer_id: UUID
    rating: Literal["up", "down"]
    comment: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None
    ) = None


class FeedbackResponse(BaseModel):
    answer_id: UUID
    rating: Literal["up", "down"]
    comment: str | None


class DocumentInfo(BaseModel):
    document_id: str
    title: str
    url: str | None
    chunk_count: int


class IngestResponse(BaseModel):
    document: DocumentInfo
    created: bool


class Citation(BaseModel):
    citation: int
    document_id: str
    chunk_id: str
    title: str
    section: str
    url: str | None
    excerpt: str


class QueryResponse(BaseModel):
    answer_id: UUID
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    sources: list[Citation]
    retrieval_attempts: int


@dataclass(frozen=True)
class Document:
    title: str
    text: str
    url: str | None = None


@dataclass(frozen=True)
class Passage:
    section: str
    text: str


@dataclass(frozen=True)
class Chunk:
    document_id: str
    chunk_id: str
    title: str
    url: str | None
    section: str
    text: str
