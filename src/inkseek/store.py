"""SQLite schema and queries. See docs/DESIGN.md section 7.

Each method opens its own connection, so the store can be used from request
handlers and background threads alike.
"""

import sqlite3
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from inkseek.recognition import Span

DocumentStatus = Literal["queued", "processing", "ready", "failed"]
PageStatus = Literal["pending", "ready", "failed"]

SCHEMA = """
create table if not exists documents (
    id             integer primary key,
    name           text not null,
    content_hash   text not null unique,
    media_type     text not null,
    original_path  text not null,
    status         text not null,
    error          text,
    page_count     integer,
    uploaded_at    text not null
);

create table if not exists pages (
    id             integer primary key,
    document_id    integer not null references documents(id),
    page_number    integer not null,
    content_hash   text not null,
    image_path     text not null,
    width          integer not null,
    height         integer not null,
    status         text not null,
    error          text,
    unique (document_id, page_number)
);

create table if not exists transcripts (
    id             integer primary key,
    page_id        integer not null references pages(id),
    engine         text not null,
    engine_version text not null,
    text           text not null,
    created_at     text not null,
    unique (page_id, engine, engine_version)
);

create table if not exists spans (
    id             integer primary key,
    transcript_id  integer not null references transcripts(id),
    text           text not null,
    x0 real not null, y0 real not null, x1 real not null, y1 real not null,
    ordinal        integer not null
);

create virtual table if not exists transcripts_fts using fts5(
    text, content = 'transcripts', content_rowid = 'id', tokenize = 'trigram'
);

-- Keep the external-content index in step with transcripts (the FTS5 documented pattern).
create trigger if not exists transcripts_ai after insert on transcripts begin
    insert into transcripts_fts(rowid, text) values (new.id, new.text);
end;
create trigger if not exists transcripts_ad after delete on transcripts begin
    insert into transcripts_fts(transcripts_fts, rowid, text)
    values ('delete', old.id, old.text);
end;
create trigger if not exists transcripts_au after update on transcripts begin
    insert into transcripts_fts(transcripts_fts, rowid, text)
    values ('delete', old.id, old.text);
    insert into transcripts_fts(rowid, text) values (new.id, new.text);
end;
"""


@dataclass(frozen=True)
class DocumentRow:
    id: int
    name: str
    content_hash: str
    media_type: str
    original_path: str
    status: DocumentStatus
    error: str | None
    page_count: int | None
    uploaded_at: str


@dataclass(frozen=True)
class PageRow:
    id: int
    document_id: int
    page_number: int
    content_hash: str
    image_path: str
    width: int
    height: int
    status: PageStatus
    error: str | None


@dataclass(frozen=True)
class TranscriptRow:
    id: int
    page_id: int
    engine: str
    engine_version: str
    text: str
    created_at: str


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("pragma journal_mode = wal")
        conn.execute("pragma foreign_keys = on")
        try:
            yield conn
        finally:
            conn.close()

    # documents

    def insert_document(
        self, *, name: str, content_hash: str, media_type: str, original_path: str
    ) -> DocumentRow:
        with self.connect() as conn:
            cursor = conn.execute(
                """insert into documents
                   (name, content_hash, media_type, original_path, status, uploaded_at)
                   values (?, ?, ?, ?, 'queued', ?)""",
                (name, content_hash, media_type, original_path, utc_now()),
            )
            assert cursor.lastrowid is not None
            return self._document(conn, cursor.lastrowid)

    def get_document(self, document_id: int) -> DocumentRow | None:
        with self.connect() as conn:
            row = conn.execute("select * from documents where id = ?", (document_id,)).fetchone()
            return _document_row(row) if row else None

    def get_document_by_hash(self, content_hash: str) -> DocumentRow | None:
        with self.connect() as conn:
            row = conn.execute(
                "select * from documents where content_hash = ?", (content_hash,)
            ).fetchone()
            return _document_row(row) if row else None

    def list_documents(self) -> list[DocumentRow]:
        with self.connect() as conn:
            rows = conn.execute("select * from documents order by uploaded_at desc, id desc")
            return [_document_row(row) for row in rows]

    def list_documents_with_status(self, status: DocumentStatus) -> list[DocumentRow]:
        with self.connect() as conn:
            rows = conn.execute("select * from documents where status = ? order by id", (status,))
            return [_document_row(row) for row in rows]

    def set_document_status(
        self, document_id: int, status: DocumentStatus, *, error: str | None = None
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "update documents set status = ?, error = ? where id = ?",
                (status, error, document_id),
            )

    def set_document_page_count(self, document_id: int, page_count: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "update documents set page_count = ? where id = ?", (page_count, document_id)
            )

    def delete_document(self, document_id: int) -> list[PageRow]:
        """Remove the document with its pages, transcripts and spans; return the pages removed.

        The transcript delete trigger takes the text out of the search index in the same
        transaction.
        """
        with self.connect() as conn:
            conn.execute("begin")
            pages = [
                _page_row(row)
                for row in conn.execute(
                    "select * from pages where document_id = ? order by page_number",
                    (document_id,),
                )
            ]
            conn.execute(
                """delete from spans where transcript_id in (
                     select transcripts.id from transcripts
                     join pages on pages.id = transcripts.page_id
                     where pages.document_id = ?)""",
                (document_id,),
            )
            conn.execute(
                "delete from transcripts where page_id in "
                "(select id from pages where document_id = ?)",
                (document_id,),
            )
            conn.execute("delete from pages where document_id = ?", (document_id,))
            conn.execute("delete from documents where id = ?", (document_id,))
            conn.execute("commit")
            return pages

    def image_in_use(self, image_path: str) -> bool:
        """True if any page still points at this render."""
        with self.connect() as conn:
            row = conn.execute(
                "select 1 from pages where image_path = ? limit 1", (image_path,)
            ).fetchone()
            return row is not None

    def requeue_interrupted(self) -> int:
        """Documents left in `processing` by a stopped server go back to `queued`."""
        with self.connect() as conn:
            cursor = conn.execute(
                "update documents set status = 'queued', error = null where status = 'processing'"
            )
            return cursor.rowcount

    # pages

    def list_pages(self, document_id: int) -> list[PageRow]:
        with self.connect() as conn:
            rows = conn.execute(
                "select * from pages where document_id = ? order by page_number", (document_id,)
            )
            return [_page_row(row) for row in rows]

    def get_page(self, page_id: int) -> PageRow | None:
        with self.connect() as conn:
            row = conn.execute("select * from pages where id = ?", (page_id,)).fetchone()
            return _page_row(row) if row else None

    def upsert_page(
        self,
        *,
        document_id: int,
        page_number: int,
        content_hash: str,
        image_path: str,
        width: int,
        height: int,
        status: PageStatus,
        error: str | None = None,
    ) -> PageRow:
        """Insert the page, or replace its fields if (document, page_number) already exists."""
        with self.connect() as conn:
            conn.execute(
                """insert into pages
                   (document_id, page_number, content_hash, image_path,
                    width, height, status, error)
                   values (?, ?, ?, ?, ?, ?, ?, ?)
                   on conflict (document_id, page_number) do update set
                     content_hash = excluded.content_hash,
                     image_path = excluded.image_path,
                     width = excluded.width,
                     height = excluded.height,
                     status = excluded.status,
                     error = excluded.error""",
                (document_id, page_number, content_hash, image_path, width, height, status, error),
            )
            row = conn.execute(
                "select * from pages where document_id = ? and page_number = ?",
                (document_id, page_number),
            ).fetchone()
            return _page_row(row)

    def set_page_status(
        self, page_id: int, status: PageStatus, *, error: str | None = None
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "update pages set status = ?, error = ? where id = ?", (status, error, page_id)
            )

    # transcripts

    def upsert_transcript(
        self,
        *,
        page_id: int,
        engine: str,
        engine_version: str,
        text: str,
        spans: Sequence[Span] = (),
    ) -> TranscriptRow:
        """Insert the transcript, or replace its text and spans if this engine already has one."""
        with self.connect() as conn:
            conn.execute("begin")
            conn.execute(
                """insert into transcripts (page_id, engine, engine_version, text, created_at)
                   values (?, ?, ?, ?, ?)
                   on conflict (page_id, engine, engine_version) do update set
                     text = excluded.text,
                     created_at = excluded.created_at""",
                (page_id, engine, engine_version, text, utc_now()),
            )
            row = conn.execute(
                "select * from transcripts where page_id = ? and engine = ? and engine_version = ?",
                (page_id, engine, engine_version),
            ).fetchone()
            transcript_id = row["id"]
            conn.execute("delete from spans where transcript_id = ?", (transcript_id,))
            conn.executemany(
                """insert into spans (transcript_id, text, x0, y0, x1, y1, ordinal)
                   values (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (transcript_id, span.text, span.x0, span.y0, span.x1, span.y1, ordinal)
                    for ordinal, span in enumerate(spans)
                ],
            )
            conn.execute("commit")
            return _transcript_row(row)

    def get_transcript(
        self, page_id: int, engine: str, engine_version: str
    ) -> TranscriptRow | None:
        with self.connect() as conn:
            row = conn.execute(
                "select * from transcripts where page_id = ? and engine = ? and engine_version = ?",
                (page_id, engine, engine_version),
            ).fetchone()
            return _transcript_row(row) if row else None

    def list_transcripts(self, page_id: int) -> list[TranscriptRow]:
        with self.connect() as conn:
            rows = conn.execute(
                "select * from transcripts where page_id = ? order by id", (page_id,)
            )
            return [_transcript_row(row) for row in rows]

    def list_spans(self, transcript_id: int) -> list[Span]:
        with self.connect() as conn:
            rows = conn.execute(
                "select * from spans where transcript_id = ? order by ordinal", (transcript_id,)
            )
            return [
                Span(text=row["text"], x0=row["x0"], y0=row["y0"], x1=row["x1"], y1=row["y1"])
                for row in rows
            ]

    @staticmethod
    def _document(conn: sqlite3.Connection, document_id: int) -> DocumentRow:
        row = conn.execute("select * from documents where id = ?", (document_id,)).fetchone()
        return _document_row(row)


def _document_row(row: sqlite3.Row) -> DocumentRow:
    return DocumentRow(
        id=row["id"],
        name=row["name"],
        content_hash=row["content_hash"],
        media_type=row["media_type"],
        original_path=row["original_path"],
        status=row["status"],
        error=row["error"],
        page_count=row["page_count"],
        uploaded_at=row["uploaded_at"],
    )


def _page_row(row: sqlite3.Row) -> PageRow:
    return PageRow(
        id=row["id"],
        document_id=row["document_id"],
        page_number=row["page_number"],
        content_hash=row["content_hash"],
        image_path=row["image_path"],
        width=row["width"],
        height=row["height"],
        status=row["status"],
        error=row["error"],
    )


def _transcript_row(row: sqlite3.Row) -> TranscriptRow:
    return TranscriptRow(
        id=row["id"],
        page_id=row["page_id"],
        engine=row["engine"],
        engine_version=row["engine_version"],
        text=row["text"],
        created_at=row["created_at"],
    )
