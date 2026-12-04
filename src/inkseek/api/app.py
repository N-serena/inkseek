"""FastAPI application. Routes currently return fixed examples (docs/DESIGN.md section 8)."""

from typing import Annotated

from fastapi import FastAPI, Query, UploadFile
from fastapi.responses import Response

from inkseek import __version__
from inkseek.api import examples
from inkseek.api.models import (
    DocumentDetail,
    DocumentList,
    PageDetail,
    SearchResponse,
    UploadAccepted,
)


def create_app() -> FastAPI:
    # Built-in OpenTelemetry is off: nothing consumes it, and FastAPI 0.165's
    # telemetry fails against opentelemetry-api 1.46 at request time.
    app = FastAPI(
        title="inkseek",
        version=__version__,
        telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False},
    )

    @app.post("/api/documents", status_code=202, response_model=UploadAccepted)
    async def upload_document(file: UploadFile) -> UploadAccepted:
        return examples.UPLOAD_ACCEPTED.model_copy(update={"name": file.filename or "upload"})

    @app.get("/api/documents", response_model=DocumentList)
    async def list_documents() -> DocumentList:
        return examples.DOCUMENT_LIST

    @app.get("/api/documents/{document_id}", response_model=DocumentDetail)
    async def get_document(document_id: int) -> DocumentDetail:
        return examples.DOCUMENT_DETAIL.model_copy(update={"id": document_id})

    @app.get(
        "/api/documents/{document_id}/original",
        response_class=Response,
        responses={200: {"content": {"application/octet-stream": {}}}},
    )
    async def get_original(document_id: int) -> Response:
        return Response(
            content=examples.ORIGINAL_BYTES,
            media_type=examples.ORIGINAL_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="document-{document_id}"'},
        )

    @app.get("/api/search", response_model=SearchResponse)
    async def search(
        q: Annotated[str, Query(min_length=1)],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> SearchResponse:
        return examples.SEARCH_RESPONSE

    @app.get("/api/pages/{page_id}", response_model=PageDetail)
    async def get_page(page_id: int) -> PageDetail:
        return examples.PAGE_DETAIL.model_copy(
            update={"id": page_id, "image_url": examples.page_image_url(page_id)}
        )

    @app.get(
        "/api/pages/{page_id}/image",
        response_class=Response,
        responses={200: {"content": {"image/png": {}}}},
    )
    async def get_page_image(page_id: int) -> Response:
        return Response(content=examples.PAGE_IMAGE_PNG, media_type="image/png")

    return app


app = create_app()
