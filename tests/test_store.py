from inkseek.config import Settings
from inkseek.store import Store


def test_schema_is_created_and_reopening_is_safe(settings: Settings) -> None:
    Store(settings.db_path)
    store = Store(settings.db_path)
    with store.connect() as conn:
        names = {row["name"] for row in conn.execute("select name from sqlite_master")}
    assert {"documents", "pages", "transcripts", "spans", "transcripts_fts"} <= names


def test_insert_and_fetch_document(store: Store) -> None:
    inserted = store.insert_document(
        name="notes.pdf",
        content_hash="abc",
        media_type="application/pdf",
        original_path="originals/abc",
    )
    assert inserted.status == "queued"
    assert inserted.page_count is None
    assert inserted.uploaded_at.endswith("Z")
    assert store.get_document(inserted.id) == inserted
    assert store.get_document_by_hash("abc") == inserted
    assert store.get_document(999) is None
    assert store.get_document_by_hash("nope") is None


def test_list_documents_newest_first(store: Store) -> None:
    first = store.insert_document(
        name="a.pdf", content_hash="a", media_type="application/pdf", original_path="originals/a"
    )
    second = store.insert_document(
        name="b.png", content_hash="b", media_type="image/png", original_path="originals/b"
    )
    assert [doc.id for doc in store.list_documents()] == [second.id, first.id]
    assert store.list_pages(first.id) == []


def test_status_updates_and_requeue(store: Store) -> None:
    doc = store.insert_document(
        name="a.pdf", content_hash="a", media_type="application/pdf", original_path="originals/a"
    )
    store.set_document_status(doc.id, "failed", error="boom")
    failed = store.get_document(doc.id)
    assert failed is not None and (failed.status, failed.error) == ("failed", "boom")

    store.set_document_status(doc.id, "processing")
    assert store.list_documents_with_status("processing") == [store.get_document(doc.id)]
    assert store.requeue_interrupted() == 1
    assert store.list_documents_with_status("queued") == [store.get_document(doc.id)]
    assert store.requeue_interrupted() == 0

    store.set_document_page_count(doc.id, 3)
    counted = store.get_document(doc.id)
    assert counted is not None and counted.page_count == 3


def test_upsert_page_inserts_then_replaces(store: Store) -> None:
    doc = store.insert_document(
        name="a.pdf", content_hash="a", media_type="application/pdf", original_path="originals/a"
    )
    first = store.upsert_page(
        document_id=doc.id,
        page_number=1,
        content_hash="h1",
        image_path="renders/h1.png",
        width=10,
        height=20,
        status="ready",
    )
    assert store.get_page(first.id) == first
    assert store.get_page(999) is None

    replaced = store.upsert_page(
        document_id=doc.id,
        page_number=1,
        content_hash="h2",
        image_path="",
        width=10,
        height=20,
        status="failed",
        error="oops",
    )
    assert replaced.id == first.id
    assert (replaced.content_hash, replaced.status, replaced.error) == ("h2", "failed", "oops")
    assert store.list_pages(doc.id) == [replaced]
