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
