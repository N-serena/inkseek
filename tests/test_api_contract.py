"""The routes and shapes in docs/DESIGN.md section 8."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from inkseek.api.app import create_app
from inkseek.api.models import (
    DocumentDetail,
    DocumentList,
    PageDetail,
    SearchResponse,
    UploadAccepted,
)
from inkseek.config import Settings
from tests.conftest import PDF_BYTES, PNG_BYTES

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "frontend" / "src" / "api" / "openapi.json"


def upload(client: TestClient, name: str, data: bytes) -> UploadAccepted:
    response = client.post(
        "/api/documents", files={"file": (name, data, "application/octet-stream")}
    )
    assert response.status_code == 202, response.text
    return UploadAccepted.model_validate(response.json())


def test_upload_then_list_and_detail(client: TestClient) -> None:
    accepted = upload(client, "notes.pdf", PDF_BYTES)
    assert accepted.name == "notes.pdf"
    assert accepted.status == "queued"
    assert accepted.page_count is None

    listed = DocumentList.model_validate(client.get("/api/documents").json())
    assert [doc.id for doc in listed.documents] == [accepted.id]

    detail = DocumentDetail.model_validate(client.get(f"/api/documents/{accepted.id}").json())
    assert detail.name == "notes.pdf"
    assert detail.error is None
    assert detail.pages == []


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
    accepted = upload(TestClient(create_app(settings)), "notes.pdf", PDF_BYTES)
    reopened = TestClient(create_app(settings))
    assert reopened.get(f"/api/documents/{accepted.id}").status_code == 200
    assert reopened.get(f"/api/documents/{accepted.id}/original").content == PDF_BYTES


def test_search_returns_hits(client: TestClient) -> None:
    body = SearchResponse.model_validate(client.get("/api/search", params={"q": "eigen"}).json())
    assert body.results
    assert body.results[0].snippet


def test_search_requires_query(client: TestClient) -> None:
    assert client.get("/api/search").status_code == 422
    assert client.get("/api/search", params={"q": ""}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "limit": 0}).status_code == 422


def test_page_detail(client: TestClient) -> None:
    body = PageDetail.model_validate(client.get("/api/pages/2").json())
    assert body.id == 2
    assert body.image_url == "/api/pages/2/image"
    assert isinstance(body.spans, list)


def test_page_image_is_png(client: TestClient) -> None:
    response = client.get("/api/pages/2/image")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")


def test_committed_schema_matches_app(settings: Settings) -> None:
    """The frontend generates its types from the committed schema; it must not drift."""
    committed = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert committed == create_app(settings).openapi(), (
        "frontend/src/api/openapi.json is stale; regenerate it with: "
        "inkseek openapi > frontend/src/api/openapi.json"
    )
