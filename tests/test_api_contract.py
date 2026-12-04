"""The routes and shapes in docs/DESIGN.md section 8, served as examples for now."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inkseek.api.app import create_app
from inkseek.api.models import (
    DocumentDetail,
    DocumentList,
    PageDetail,
    SearchResponse,
    UploadAccepted,
)

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "frontend" / "src" / "api" / "openapi.json"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_upload_is_accepted(client: TestClient) -> None:
    upload = {"file": ("notes.pdf", b"%PDF-1.4", "application/pdf")}
    response = client.post("/api/documents", files=upload)
    assert response.status_code == 202
    body = UploadAccepted.model_validate(response.json())
    assert body.name == "notes.pdf"
    assert body.status == "queued"


def test_upload_requires_a_file(client: TestClient) -> None:
    assert client.post("/api/documents").status_code == 422


def test_list_documents(client: TestClient) -> None:
    body = DocumentList.model_validate(client.get("/api/documents").json())
    assert body.documents


def test_document_detail_has_pages(client: TestClient) -> None:
    body = DocumentDetail.model_validate(client.get("/api/documents/1").json())
    assert body.id == 1
    assert all(page.thumbnail_url.startswith("/api/pages/") for page in body.pages)


def test_original_download(client: TestClient) -> None:
    response = client.get("/api/documents/1/original")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]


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


def test_committed_schema_matches_app() -> None:
    """The frontend generates its types from the committed schema; it must not drift."""
    committed = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert committed == create_app().openapi(), (
        "frontend/src/api/openapi.json is stale; regenerate it with: "
        "inkseek openapi > frontend/src/api/openapi.json"
    )
