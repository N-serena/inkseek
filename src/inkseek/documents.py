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


# Folder import reads only files with these extensions; their bytes are still sniffed.
IMPORT_SUFFIXES = frozenset({".pdf", ".png", ".jpg", ".jpeg"})


def importable_files(folder: Path) -> list[Path]:
    """PDF, PNG and JPEG files under `folder`, subfolders included, in path order."""
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in IMPORT_SUFFIXES
    )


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


class DocumentBusy(Exception):
    """The document is queued or being processed, so it cannot be deleted yet."""


def delete_document(store: Store, settings: Settings, document: DocumentRow) -> None:
    """Remove the document's rows, its stored original and the renders no other page uses.

    Recognition results stay in the cache, so uploading the same file again costs nothing.
    Raises DocumentBusy while the document is queued or processing.
    """
    if document.status in ("queued", "processing"):
        raise DocumentBusy(f"{document.name} is still {document.status}; try again when done")
    pages = store.delete_document(document.id)
    _remove(original_path(settings, document))
    for image_path in {page.image_path for page in pages if page.image_path}:
        if not store.image_in_use(image_path):
            _remove(settings.data_dir / image_path)


def _remove(path: Path) -> None:
    # Originals are written read-only; Windows refuses to unlink a read-only file.
    try:
        path.chmod(stat.S_IREAD | stat.S_IWRITE)
        path.unlink()
    except FileNotFoundError:
        pass


def _write_once(target: Path, data: bytes) -> None:
    # Written to a sibling temp file and renamed, so a crash never leaves a partial original.
    temp = target.with_name(target.name + ".tmp")
    with open(temp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, target)
    target.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
