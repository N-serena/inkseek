"""Run a document through render -> recognize -> store, in a background thread.

Status flow: document queued -> processing -> ready | failed; page pending -> ready | failed.
Each page is its own store transaction, so a crash mid-document loses at most one page,
and a re-run picks up only pages whose render changed, that failed before, or that have
no transcript from the current engine version yet.
"""

import logging
import os
import queue
import threading
from pathlib import Path

from inkseek import documents, render
from inkseek.cache import Cache
from inkseek.config import Settings
from inkseek.recognition import Engine
from inkseek.store import DocumentRow, PageRow, Store

log = logging.getLogger(__name__)


class DocumentFailed(Exception):
    pass


def process_document(
    store: Store, settings: Settings, engine: Engine, document_id: int
) -> DocumentRow:
    document = store.get_document(document_id)
    if document is None:
        raise DocumentFailed(f"document {document_id} does not exist")

    store.set_document_status(document.id, "processing")
    cache = Cache(settings.cache_dir)
    try:
        source = documents.original_path(settings, document)
        count = render.page_count(source, document.media_type)
        if count == 0:
            raise DocumentFailed("document has no pages")
        store.set_document_page_count(document.id, count)
        existing = {page.page_number: page for page in store.list_pages(document.id)}
        failures = 0
        total = 0
        recognized = 0
        for rendered in render.render(source, document.media_type, dpi=settings.render_dpi):
            total += 1
            try:
                recognized += _process_page(
                    store,
                    settings,
                    cache,
                    engine,
                    document.id,
                    rendered,
                    existing.get(rendered.page_number),
                )
            except Exception as exc:
                failures += 1
                log.exception("page %s of document %s failed", rendered.page_number, document.id)
                image = _image_path(settings, rendered)
                store.upsert_page(
                    document_id=document.id,
                    page_number=rendered.page_number,
                    content_hash=rendered.content_hash,
                    image_path=_relative(settings, image) if image.exists() else "",
                    width=rendered.width,
                    height=rendered.height,
                    status="failed",
                    error=str(exc),
                )
        log.info(
            "document %s: %s pages, %s sent to %s, %s failed",
            document.id,
            total,
            recognized,
            engine.id,
            failures,
        )
    except Exception as exc:
        log.exception("document %s failed", document.id)
        store.set_document_status(document.id, "failed", error=str(exc))
    else:
        if failures:
            store.set_document_status(
                document.id, "failed", error=f"{failures} of {total} pages failed"
            )
        else:
            store.set_document_status(document.id, "ready")

    refreshed = store.get_document(document.id)
    assert refreshed is not None
    return refreshed


def _process_page(
    store: Store,
    settings: Settings,
    cache: Cache,
    engine: Engine,
    document_id: int,
    rendered: render.RenderedPage,
    existing: PageRow | None,
) -> int:
    """Store the render and a transcript for one page. Returns 1 if the engine was called."""
    if (
        existing
        and existing.status == "ready"
        and existing.content_hash == rendered.content_hash
        and store.get_transcript(existing.id, engine.id, engine.version) is not None
    ):
        return 0
    image = _image_path(settings, rendered)
    if not image.exists():
        _write_atomic(image, rendered.png)
    page = store.upsert_page(
        document_id=document_id,
        page_number=rendered.page_number,
        content_hash=rendered.content_hash,
        image_path=_relative(settings, image),
        width=rendered.width,
        height=rendered.height,
        status="pending",
    )
    transcript = cache.get(engine, rendered.content_hash)
    called = 0
    if transcript is None:
        transcript = engine.recognize(rendered.png)
        cache.put(engine, rendered.content_hash, transcript)
        called = 1
    store.upsert_transcript(
        page_id=page.id,
        engine=transcript.engine,
        engine_version=transcript.engine_version,
        text=transcript.text,
        spans=transcript.spans,
    )
    store.set_page_status(page.id, "ready")
    return called


def _image_path(settings: Settings, rendered: render.RenderedPage) -> Path:
    return settings.renders_dir / f"{rendered.content_hash}.png"


def _relative(settings: Settings, path: Path) -> str:
    return str(path.relative_to(settings.data_dir))


def _write_atomic(target: Path, data: bytes) -> None:
    temp = target.with_name(target.name + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, target)


class Processor:
    """One worker thread draining a queue of document ids."""

    def __init__(self, store: Store, settings: Settings, engine: Engine) -> None:
        self._store = store
        self._settings = settings
        self._engine = engine
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        requeued = self._store.requeue_interrupted()
        if requeued:
            log.info("requeued %s interrupted document(s)", requeued)
        for document in self._store.list_documents_with_status("queued"):
            self._queue.put(document.id)
        self._thread = threading.Thread(target=self._run, name="inkseek-processor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is None:
            return
        self._queue.put(None)
        self._thread.join()
        self._thread = None

    def enqueue(self, document_id: int) -> None:
        self._queue.put(document_id)

    def wait_idle(self, timeout: float) -> bool:
        """Block until the queue has been drained; False if that took longer than timeout."""
        deadline = threading.Event()
        timer = threading.Timer(timeout, deadline.set)
        timer.start()
        try:
            while self._queue.unfinished_tasks and not deadline.is_set():
                deadline.wait(0.02)
            return not self._queue.unfinished_tasks
        finally:
            timer.cancel()

    def _run(self) -> None:
        while True:
            document_id = self._queue.get()
            try:
                if document_id is None:
                    return
                process_document(self._store, self._settings, self._engine, document_id)
            except Exception:
                log.exception("processor crashed on document %s", document_id)
            finally:
                self._queue.task_done()
