"""The routes and shapes in docs/DESIGN.md section 8."""

import io
import json
from pathlib import Path
from typing import cast

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from inkseek.api.app import create_app
from inkseek.api.models import (
    DocumentDetail,
    DocumentList,
    PageDetail,
    PageSummary,
    SearchResponse,
    UploadAccepted,
)
from inkseek.config import Settings
from inkseek.processing import Processor
from tests.conftest import PDF_BYTES, PNG_BYTES, FakeEngine, make_pdf

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "frontend" / "src" / "api" / "openapi.json"


def upload(client: TestClient, name: str, data: bytes) -> UploadAccepted:
    response = client.post(
        "/api/documents", files={"file": (name, data, "application/octet-stream")}
    )
    assert response.status_code == 202, response.text
    return UploadAccepted.model_validate(response.json())


def wait_for_processing(client: TestClient) -> None:
    processor = cast(Processor, cast(FastAPI, client.app).state.processor)
    assert processor.wait_idle(timeout=10), "processing did not finish in time"


def pages_of(client: TestClient, document_id: int) -> list[PageSummary]:
    return DocumentDetail.model_validate(client.get(f"/api/documents/{document_id}").json()).pages


def test_upload_is_queued_then_processed(client: TestClient, engine: FakeEngine) -> None:
    accepted = upload(client, "notes.pdf", make_pdf(["one", "two"]))
    assert accepted.status == "queued"
    assert accepted.page_count is None

    wait_for_processing(client)
    assert engine.calls == 2

    listed = DocumentList.model_validate(client.get("/api/documents").json())
    assert [doc.id for doc in listed.documents] == [accepted.id]
    assert listed.documents[0].status == "ready"
    assert listed.documents[0].page_count == 2

    detail = DocumentDetail.model_validate(client.get(f"/api/documents/{accepted.id}").json())
    assert detail.error is None
    assert [page.page_number for page in detail.pages] == [1, 2]
    assert all(page.status == "ready" for page in detail.pages)
    assert all(page.thumbnail_url == f"/api/pages/{page.id}/image" for page in detail.pages)


def test_broken_upload_is_reported_as_failed(client: TestClient) -> None:
    accepted = upload(client, "broken.pdf", PDF_BYTES)
    wait_for_processing(client)
    detail = DocumentDetail.model_validate(client.get(f"/api/documents/{accepted.id}").json())
    assert detail.status == "failed"
    assert detail.error


def test_upload_same_bytes_twice_yields_one_document(client: TestClient) -> None:
    first = upload(client, "a.pdf", PDF_BYTES)
    second = upload(client, "b.pdf", PDF_BYTES)
    assert first.id == second.id
    assert second.name == "a.pdf"
    assert len(DocumentList.model_validate(client.get("/api/documents").json()).documents) == 1


def test_upload_rejects_other_file_types(client: TestClient) -> None:
    response = client.post("/api/documents", files={"file": ("x.txt", b"hello", "text/plain")})
    assert response.status_code == 415
    assert client.post("/api/documents").status_code == 422


def test_original_download_is_byte_identical(client: TestClient) -> None:
    accepted = upload(client, "week 3.png", PNG_BYTES)
    response = client.get(f"/api/documents/{accepted.id}/original")
    assert response.status_code == 200
    assert response.content == PNG_BYTES
    assert response.headers["content-type"] == "image/png"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment")
    assert "week%203.png" in disposition


def test_unknown_document_is_404(client: TestClient) -> None:
    assert client.get("/api/documents/999").status_code == 404
    assert client.get("/api/documents/999/original").status_code == 404


def test_data_survives_app_restart(settings: Settings) -> None:
    with TestClient(create_app(settings, FakeEngine())) as first:
        accepted = upload(first, "notes.pdf", make_pdf(["x"]))
        wait_for_processing(first)
    with TestClient(create_app(settings, FakeEngine())) as reopened:
        detail = DocumentDetail.model_validate(reopened.get(f"/api/documents/{accepted.id}").json())
        assert detail.status == "ready"
        assert len(detail.pages) == 1
        assert reopened.get(f"/api/documents/{accepted.id}/original").status_code == 200


def test_search_returns_ranked_hits_for_processed_pages(client: TestClient) -> None:
    accepted = upload(client, "notes.pdf", make_pdf(["one", "two"]))
    wait_for_processing(client)

    body = SearchResponse.model_validate(
        client.get("/api/search", params={"q": "second line", "limit": 1}).json()
    )
    assert len(body.results) == 1
    hit = body.results[0]
    assert hit.document_id == accepted.id
    assert hit.document_name == "notes.pdf"
    assert hit.page_number in (1, 2)
    assert "second line" in hit.snippet
    assert hit.thumbnail_url == f"/api/pages/{hit.page_id}/image"

    everything = SearchResponse.model_validate(
        client.get("/api/search", params={"q": "second line"}).json()
    )
    assert len(everything.results) == 2
    nothing = SearchResponse.model_validate(
        client.get("/api/search", params={"q": "zzzzzzzz"}).json()
    )
    assert nothing.results == []


def test_search_requires_query(client: TestClient) -> None:
    assert client.get("/api/search").status_code == 422
    assert client.get("/api/search", params={"q": ""}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "limit": 0}).status_code == 422


def test_page_detail_and_image(client: TestClient) -> None:
    accepted = upload(client, "notes.pdf", make_pdf(["one", "two"]))
    wait_for_processing(client)
    second = pages_of(client, accepted.id)[1]

    body = PageDetail.model_validate(client.get(f"/api/pages/{second.id}").json())
    assert body.document_id == accepted.id
    assert body.document_name == "notes.pdf"
    assert body.page_number == 2
    assert body.status == "ready"
    assert body.error is None
    assert body.image_url == f"/api/pages/{second.id}/image"
    assert body.transcript is not None
    assert "second line" in body.transcript
    assert body.spans == []

    response = client.get(body.image_url)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.format == "PNG"
        assert image.size == (body.width, body.height)


def test_failed_page_reports_its_error_and_keeps_its_image(settings: Settings) -> None:
    with TestClient(create_app(settings, FakeEngine(fail_calls={1}))) as client:
        accepted = upload(client, "notes.pdf", make_pdf(["one", "two"]))
        wait_for_processing(client)
        first = pages_of(client, accepted.id)[0]

        body = PageDetail.model_validate(client.get(f"/api/pages/{first.id}").json())
        assert body.status == "failed"
        assert body.error == "fake failure on call 1"
        assert body.transcript is None
        assert client.get(body.image_url).status_code == 200


def test_unknown_page_is_404(client: TestClient) -> None:
    assert client.get("/api/pages/999").status_code == 404
    assert client.get("/api/pages/999/image").status_code == 404


def test_committed_schema_matches_app(settings: Settings) -> None:
    """The frontend generates its types from the committed schema; it must not drift."""
    committed = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert committed == create_app(settings, FakeEngine()).openapi(), (
        "frontend/src/api/openapi.json is stale; regenerate it with: "
        "inkseek openapi > frontend/src/api/openapi.json"
    )
