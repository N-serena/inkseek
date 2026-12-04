import os
import stat

import pytest

from inkseek import documents
from inkseek.config import Settings
from inkseek.store import Store
from tests.conftest import PDF_BYTES, PNG_BYTES


def test_sniff_media_type() -> None:
    assert documents.sniff_media_type(PDF_BYTES) == "application/pdf"
    assert documents.sniff_media_type(PNG_BYTES) == "image/png"
    assert documents.sniff_media_type(b"\xff\xd8\xff\xe0JFIF") == "image/jpeg"
    with pytest.raises(documents.UnsupportedMediaType):
        documents.sniff_media_type(b"hello")


def test_safe_name_strips_directories() -> None:
    assert documents.safe_name("C:\\Users\\me\\notes.pdf") == "notes.pdf"
    assert documents.safe_name("../../etc/passwd") == "passwd"
    assert documents.safe_name(None) == "upload"
    assert documents.safe_name("   ") == "upload"


def test_upload_writes_original_once_read_only(store: Store, settings: Settings) -> None:
    document = documents.accept_upload(store, settings, filename="notes.pdf", data=PDF_BYTES)

    path = documents.original_path(settings, document)
    assert path.read_bytes() == PDF_BYTES
    assert path.name == document.content_hash
    assert not (stat.S_IMODE(os.stat(path).st_mode) & stat.S_IWRITE)
    assert not path.with_name(path.name + ".tmp").exists()
    assert document.media_type == "application/pdf"
    assert document.status == "queued"


def test_same_bytes_uploaded_twice_returns_existing_document(
    store: Store, settings: Settings
) -> None:
    first = documents.accept_upload(store, settings, filename="a.pdf", data=PDF_BYTES)
    with pytest.raises(documents.AlreadyExists) as exc:
        documents.accept_upload(store, settings, filename="b.pdf", data=PDF_BYTES)
    assert exc.value.document == first
    assert len(store.list_documents()) == 1
    assert len(list(settings.originals_dir.iterdir())) == 1


def test_unsupported_bytes_are_rejected_before_anything_is_written(
    store: Store, settings: Settings
) -> None:
    with pytest.raises(documents.UnsupportedMediaType):
        documents.accept_upload(store, settings, filename="x.txt", data=b"plain text")
    assert store.list_documents() == []
    assert list(settings.originals_dir.iterdir()) == []
