from pathlib import Path

import pytest

from inkseek import documents, processing, render
from inkseek.config import Settings
from inkseek.store import Store
from tests.conftest import make_pdf, make_png


def upload(store: Store, settings: Settings, name: str, data: bytes) -> int:
    return documents.accept_upload(store, settings, filename=name, data=data).id


def rendered_files(settings: Settings) -> set[str]:
    return {path.name for path in settings.renders_dir.iterdir()}


def test_document_becomes_ready_with_one_png_per_page(store: Store, settings: Settings) -> None:
    document_id = upload(store, settings, "two.pdf", make_pdf(["a", "b"]))

    result = processing.process_document(store, settings, document_id)

    assert result.status == "ready"
    assert result.error is None
    assert result.page_count == 2
    pages = store.list_pages(document_id)
    assert [page.page_number for page in pages] == [1, 2]
    assert all(page.status == "ready" for page in pages)
    for page in pages:
        image = settings.data_dir / page.image_path
        assert image.name == f"{page.content_hash}.png"
        assert image.read_bytes().startswith(b"\x89PNG")
    assert len(rendered_files(settings)) == 2


def test_rerun_does_no_work_for_unchanged_pages(
    store: Store, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    document_id = upload(store, settings, "one.pdf", make_pdf(["a"]))
    processing.process_document(store, settings, document_id)
    (page_before,) = store.list_pages(document_id)

    writes: list[Path] = []

    def record_write(target: Path, data: bytes) -> None:
        writes.append(target)

    monkeypatch.setattr(processing, "_write_atomic", record_write)
    result = processing.process_document(store, settings, document_id)

    assert result.status == "ready"
    assert writes == []
    assert store.list_pages(document_id) == [page_before]


def test_image_upload_is_one_page(store: Store, settings: Settings) -> None:
    document_id = upload(store, settings, "scan.png", make_png())
    result = processing.process_document(store, settings, document_id)
    assert result.status == "ready"
    assert result.page_count == 1
    assert len(store.list_pages(document_id)) == 1


def test_page_failure_is_recorded_and_rerun_recovers(
    store: Store, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    document_id = upload(store, settings, "two.pdf", make_pdf(["a", "b"]))
    original_store_page = processing._store_page  # pyright: ignore[reportPrivateUsage]

    def flaky(
        store_: Store,
        settings_: Settings,
        doc_id: int,
        rendered: render.RenderedPage,
        existing: object,
    ) -> None:
        if rendered.page_number == 2:
            raise RuntimeError("disk full")
        original_store_page(store_, settings_, doc_id, rendered, None)

    monkeypatch.setattr(processing, "_store_page", flaky)
    result = processing.process_document(store, settings, document_id)
    assert result.status == "failed"
    assert result.error == "1 of 2 pages failed"
    first, second = store.list_pages(document_id)
    assert first.status == "ready"
    assert second.status == "failed"
    assert second.error == "disk full"

    monkeypatch.undo()
    result = processing.process_document(store, settings, document_id)
    assert result.status == "ready"
    assert all(page.status == "ready" for page in store.list_pages(document_id))


def test_unreadable_document_fails_with_error(store: Store, settings: Settings) -> None:
    document_id = upload(store, settings, "broken.pdf", b"%PDF-1.4 this is not really a pdf")
    result = processing.process_document(store, settings, document_id)
    assert result.status == "failed"
    assert result.error
    assert store.list_pages(document_id) == []


def test_processor_drains_queue_and_resumes_interrupted(store: Store, settings: Settings) -> None:
    queued = upload(store, settings, "q.pdf", make_pdf(["q"]))
    interrupted = upload(store, settings, "i.pdf", make_pdf(["i"]))
    store.set_document_status(interrupted, "processing")

    processor = processing.Processor(store, settings)
    processor.start()
    try:
        assert processor.wait_idle(timeout=10)
    finally:
        processor.stop()

    for document_id in (queued, interrupted):
        document = store.get_document(document_id)
        assert document is not None and document.status == "ready"
