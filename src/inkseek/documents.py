"""Accept an upload: store the original once under its content hash, record the document."""

import hashlib
import os
import stat
from pathlib import Path

from inkseek.config import Settings
from inkseek.store import DocumentRow, Store

# Media type is decided from the leading bytes, not from what the client claims.
_SIGNATURES: list[tuple[bytes, str]] = [
    (b"%PDF", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
]


class UnsupportedMediaType(ValueError):
    pass


def sniff_media_type(data: bytes) -> str:
    for signature, media_type in _SIGNATURES:
        if data.startswith(signature):
            return media_type
    raise UnsupportedMediaType("expected a PDF, PNG or JPEG file")


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(filename: str | None) -> str:
    name = Path(filename or "").name.strip()
    return name or "upload"


class AlreadyExists(Exception):
    """The same bytes were uploaded before; carries the existing document."""

    def __init__(self, document: DocumentRow) -> None:
        super().__init__(document.id)
        self.document = document


def accept_upload(
    store: Store, settings: Settings, *, filename: str | None, data: bytes
) -> DocumentRow:
    """Write the bytes once, read-only, and insert a queued document row.

    Raises AlreadyExists if a document with the same bytes is already recorded,
    and UnsupportedMediaType if the bytes are not a PDF, PNG or JPEG.
    """
    media_type = sniff_media_type(data)
    digest = content_hash(data)
    existing = store.get_document_by_hash(digest)
    if existing is not None:
        raise AlreadyExists(existing)

    settings.ensure_dirs()
    original = settings.originals_dir / digest
    if not original.exists():
        _write_once(original, data)

    return store.insert_document(
        name=safe_name(filename),
        content_hash=digest,
        media_type=media_type,
        original_path=str(original.relative_to(settings.data_dir)),
    )


def original_path(settings: Settings, document: DocumentRow) -> Path:
    return settings.data_dir / document.original_path


def _write_once(target: Path, data: bytes) -> None:
    # Written to a sibling temp file and renamed, so a crash never leaves a partial original.
    temp = target.with_name(target.name + ".tmp")
    with open(temp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, target)
    target.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
