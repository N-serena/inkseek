"""Response models. See docs/DESIGN.md section 8."""

from typing import Literal

from pydantic import BaseModel

DocumentStatus = Literal["queued", "processing", "ready", "failed"]
PageStatus = Literal["pending", "ready", "failed"]


class UploadAccepted(BaseModel):
    id: int
    name: str
    status: DocumentStatus
    page_count: int | None


class DocumentSummary(BaseModel):
    id: int
    name: str
    status: DocumentStatus
    page_count: int | None
    uploaded_at: str


class DocumentList(BaseModel):
    documents: list[DocumentSummary]


class PageSummary(BaseModel):
    id: int
    page_number: int
    status: PageStatus
    thumbnail_url: str


class DocumentDetail(BaseModel):
    id: int
    name: str
    status: DocumentStatus
    error: str | None
    page_count: int | None
    pages: list[PageSummary]


class SearchHit(BaseModel):
    page_id: int
    document_id: int
    document_name: str
    page_number: int
    score: float
    snippet: str
    thumbnail_url: str


class SearchResponse(BaseModel):
    results: list[SearchHit]


class Span(BaseModel):
    """A piece of recognized text and its box as fractions of page size, 0..1."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float


class PageDetail(BaseModel):
    id: int
    document_id: int
    document_name: str
    page_number: int
    status: PageStatus
    error: str | None
    image_url: str
    width: int
    height: int
    transcript: str | None
    spans: list[Span]
