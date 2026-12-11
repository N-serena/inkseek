"""FastAPI application: the routes in docs/DESIGN.md section 8."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response

from inkseek import __version__, documents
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
from inkseek.config import Settings
from inkseek.processing import Processor
from inkseek.recognition import Engine, engine_from_spec
from inkseek.search import FtsSearcher
from inkseek.store import DocumentRow, PageRow, Store

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Not found"}}


def page_image_url(page_id: int) -> str:
    return f"/api/pages/{page_id}/image"


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.ensure_dirs()
    store = Store(settings.db_path)
    engine = engine or engine_from_spec(settings.engine, settings.claude_model)
    processor = Processor(store, settings, engine)
    searcher = FtsSearcher(store, engine.id, engine.version)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        processor.start()
        try:
            yield
        finally:
            processor.stop()

    # Built-in OpenTelemetry is off: nothing consumes it, and FastAPI 0.165's
    # telemetry fails against opentelemetry-api 1.46 at request time.
    app = FastAPI(
        title="inkseek",
        version=__version__,
        lifespan=lifespan,
        telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False},
    )
    app.state.settings = settings
    app.state.store = store
    app.state.engine = engine
    app.state.processor = processor
    app.state.searcher = searcher

    def get_document_or_404(document_id: int) -> DocumentRow:
        document = store.get_document(document_id)
        if document is None:
            raise HTTPException(404, "document not found")
        return document

    def get_page_or_404(page_id: int) -> PageRow:
        page = store.get_page(page_id)
        if page is None:
            raise HTTPException(404, "page not found")
        return page

    @app.post(
        "/api/documents",
        status_code=202,
        response_model=UploadAccepted,
        responses={415: {"description": "Not a PDF, PNG or JPEG"}},
    )
    async def upload_document(file: UploadFile) -> UploadAccepted:
        data = await file.read()
        try:
            document = documents.accept_upload(store, settings, filename=file.filename, data=data)
        except documents.AlreadyExists as exc:
            # Same bytes as before: the existing document stands, nothing is reprocessed.
            document = exc.document
        except documents.UnsupportedMediaType as exc:
            raise HTTPException(415, str(exc)) from exc
        else:
            processor.enqueue(document.id)
        return UploadAccepted(
            id=document.id,
            name=document.name,
            status=document.status,
            page_count=document.page_count,
        )

    @app.get("/api/documents", response_model=DocumentList)
    async def list_documents() -> DocumentList:
        return DocumentList(documents=[_summary(doc) for doc in store.list_documents()])

    @app.get("/api/documents/{document_id}", response_model=DocumentDetail, responses=NOT_FOUND)
    async def get_document(document_id: int) -> DocumentDetail:
        document = get_document_or_404(document_id)
        return DocumentDetail(
            id=document.id,
            name=document.name,
            status=document.status,
            error=document.error,
            page_count=document.page_count,
            pages=[_page_summary(page) for page in store.list_pages(document.id)],
        )

    @app.delete(
        "/api/documents/{document_id}",
        status_code=204,
        response_class=Response,
        responses={**NOT_FOUND, 409: {"description": "Still queued or processing"}},
    )
    async def delete_document(document_id: int) -> Response:
        document = get_document_or_404(document_id)
        try:
            documents.delete_document(store, settings, document)
        except documents.DocumentBusy as exc:
            raise HTTPException(409, str(exc)) from exc
        return Response(status_code=204)

    @app.get(
        "/api/documents/{document_id}/original",
        response_class=Response,
        responses={200: {"content": {"application/octet-stream": {}}}, **NOT_FOUND},
    )
    async def get_original(document_id: int) -> Response:
        document = get_document_or_404(document_id)
        return FileResponse(
            documents.original_path(settings, document),
            media_type=document.media_type,
            filename=document.name,
        )

    @app.get("/api/search", response_model=SearchResponse)
    async def search(
        q: Annotated[str, Query(min_length=1)],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> SearchResponse:
        results: list[SearchHit] = []
        for hit in searcher.search(q, limit):
            page = store.get_page(hit.page_id)
            document = store.get_document(page.document_id) if page else None
            if page is None or document is None:
                continue
            results.append(
                SearchHit(
                    page_id=page.id,
                    document_id=document.id,
                    document_name=document.name,
                    page_number=page.page_number,
                    score=hit.score,
                    snippet=hit.snippet,
                    thumbnail_url=page_image_url(page.id),
                )
            )
        return SearchResponse(results=results)

    @app.get("/api/pages/{page_id}", response_model=PageDetail, responses=NOT_FOUND)
    async def get_page(page_id: int) -> PageDetail:
        """The page with the transcript of the configured engine, the one search reads."""
        page = get_page_or_404(page_id)
        document = get_document_or_404(page.document_id)
        transcript = store.get_transcript(page.id, engine.id, engine.version)
        spans = store.list_spans(transcript.id) if transcript else []
        return PageDetail(
            id=page.id,
            document_id=document.id,
            document_name=document.name,
            page_number=page.page_number,
            status=page.status,
            error=page.error,
            image_url=page_image_url(page.id),
            width=page.width,
            height=page.height,
            transcript=transcript.text if transcript else None,
            spans=[Span(text=s.text, x0=s.x0, y0=s.y0, x1=s.x1, y1=s.y1) for s in spans],
        )

    @app.get(
        "/api/pages/{page_id}/image",
        response_class=Response,
        responses={200: {"content": {"image/png": {}}}, **NOT_FOUND},
    )
    async def get_page_image(page_id: int) -> Response:
        page = get_page_or_404(page_id)
        image = settings.data_dir / page.image_path
        # A page that failed before its render was written has no image yet.
        if not page.image_path or not image.is_file():
            raise HTTPException(404, "page image not found")
        return FileResponse(image, media_type="image/png")

    return app


def _summary(document: DocumentRow) -> DocumentSummary:
    return DocumentSummary(
        id=document.id,
        name=document.name,
        status=document.status,
        page_count=document.page_count,
        uploaded_at=document.uploaded_at,
    )


def _page_summary(page: PageRow) -> PageSummary:
    return PageSummary(
        id=page.id,
        page_number=page.page_number,
        status=page.status,
        thumbnail_url=page_image_url(page.id),
    )
