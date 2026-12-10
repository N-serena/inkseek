"""DELETE /api/documents/{id}: rows, index, original and unshared renders go; the cache stays."""

from fastapi.testclient import TestClient

from inkseek.config import Settings
from inkseek.store import Store
from tests.conftest import FakeEngine, make_pdf
from tests.test_api_contract import pages_of, upload, wait_for_processing


def search_hits(client: TestClient, query: str) -> int:
    return len(client.get("/api/search", params={"q": query}).json()["results"])


def test_delete_removes_the_document_its_pages_and_its_files(
    client: TestClient, settings: Settings
) -> None:
    accepted = upload(client, "notes.pdf", make_pdf(["one", "two"]))
    wait_for_processing(client)
    page_ids = [page.id for page in pages_of(client, accepted.id)]
    renders = list(settings.renders_dir.iterdir())
    assert len(renders) == 2
    assert search_hits(client, "second line") == 2

    assert client.delete(f"/api/documents/{accepted.id}").status_code == 204

    assert client.get(f"/api/documents/{accepted.id}").status_code == 404
    assert client.get("/api/documents").json()["documents"] == []
    for page_id in page_ids:
        assert client.get(f"/api/pages/{page_id}").status_code == 404
    assert search_hits(client, "second line") == 0
    assert list(settings.originals_dir.iterdir()) == []
    assert list(settings.renders_dir.iterdir()) == []
    assert list(settings.cache_dir.rglob("*.json")) != []


def test_a_render_shared_with_another_document_is_kept(
    client: TestClient, settings: Settings
) -> None:
    first = upload(client, "a.pdf", make_pdf(["same page"]))
    second = upload(client, "b.pdf", make_pdf(["same page", "other page"]))
    wait_for_processing(client)
    store = Store(settings.db_path)
    shared = store.get_page(pages_of(client, first.id)[0].id)
    kept = store.get_page(pages_of(client, second.id)[0].id)
    assert shared is not None and kept is not None
    assert shared.image_path == kept.image_path  # identical pages share one render

    assert client.delete(f"/api/documents/{first.id}").status_code == 204

    assert (settings.data_dir / kept.image_path).is_file()
    assert client.get(f"/api/pages/{kept.id}/image").status_code == 200
    assert search_hits(client, "second line") == 2


def test_uploading_a_deleted_file_again_reuses_the_cache(
    client: TestClient, engine: FakeEngine
) -> None:
    data = make_pdf(["one", "two"])
    accepted = upload(client, "notes.pdf", data)
    wait_for_processing(client)
    assert client.delete(f"/api/documents/{accepted.id}").status_code == 204

    again = upload(client, "notes.pdf", data)
    wait_for_processing(client)

    assert client.get(f"/api/documents/{again.id}").json()["status"] == "ready"
    assert client.get(f"/api/documents/{again.id}/original").content == data
    assert engine.calls == 2  # both pages came from the cache the second time
    assert search_hits(client, "second line") == 2


def test_a_document_in_progress_cannot_be_deleted(client: TestClient, settings: Settings) -> None:
    accepted = upload(client, "notes.pdf", make_pdf(["one"]))
    wait_for_processing(client)
    Store(settings.db_path).set_document_status(accepted.id, "processing")

    response = client.delete(f"/api/documents/{accepted.id}")

    assert response.status_code == 409
    assert "still processing" in response.json()["detail"]
    assert client.get(f"/api/documents/{accepted.id}").status_code == 200


def test_deleting_an_unknown_document_is_404(client: TestClient) -> None:
    assert client.delete("/api/documents/999").status_code == 404
