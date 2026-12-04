"""Fixed example responses served until the real modules exist."""

import io

from PIL import Image

from inkseek.api.models import (
    DocumentDetail,
    DocumentList,
    DocumentSummary,
    PageDetail,
    PageSummary,
    SearchHit,
    SearchResponse,
    Span,
    UploadAccepted,
)


def page_image_url(page_id: int) -> str:
    return f"/api/pages/{page_id}/image"


UPLOAD_ACCEPTED = UploadAccepted(id=1, name="linear-algebra.pdf", status="queued", page_count=None)

DOCUMENT_LIST = DocumentList(
    documents=[
        DocumentSummary(
            id=1,
            name="linear-algebra.pdf",
            status="ready",
            page_count=2,
            uploaded_at="2026-12-04T12:00:00Z",
        ),
        DocumentSummary(
            id=2,
            name="chemistry-week-3.png",
            status="processing",
            page_count=1,
            uploaded_at="2026-12-04T12:05:00Z",
        ),
    ]
)

DOCUMENT_DETAIL = DocumentDetail(
    id=1,
    name="linear-algebra.pdf",
    status="ready",
    error=None,
    page_count=2,
    pages=[
        PageSummary(id=1, page_number=1, status="ready", thumbnail_url=page_image_url(1)),
        PageSummary(id=2, page_number=2, status="ready", thumbnail_url=page_image_url(2)),
    ],
)

SEARCH_RESPONSE = SearchResponse(
    results=[
        SearchHit(
            page_id=2,
            document_id=1,
            document_name="linear-algebra.pdf",
            page_number=2,
            score=0.92,
            snippet="...the eigenvalues of A are the roots of det(A - λI)...",
            thumbnail_url=page_image_url(2),
        )
    ]
)

PAGE_DETAIL = PageDetail(
    id=2,
    document_id=1,
    document_name="linear-algebra.pdf",
    page_number=2,
    image_url=page_image_url(2),
    width=1240,
    height=1754,
    transcript="Eigenvalues\nThe eigenvalues of A are the roots of det(A - λI) = 0\n",
    spans=[Span(text="Eigenvalues", x0=0.1, y0=0.05, x1=0.4, y1=0.09)],
)


def _blank_png(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


PAGE_IMAGE_PNG = _blank_png(PAGE_DETAIL.width // 10, PAGE_DETAIL.height // 10)
ORIGINAL_BYTES = b"%PDF-1.4\n%placeholder original\n"
ORIGINAL_MEDIA_TYPE = "application/pdf"
