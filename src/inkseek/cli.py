"""Command-line entry point."""

import argparse
import io
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv

from inkseek import __version__
from inkseek.config import DATA_DIR_ENV, DEFAULT_ENGINE, ENGINE_ENV, EngineSpecError, Settings

if TYPE_CHECKING:
    from inkseek.recognition import Engine
    from inkseek.search import FtsSearcher
    from inkseek.store import Store

_ENGINE_HELP = f"${ENGINE_ENV} or {DEFAULT_ENGINE}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inkseek")
    parser.add_argument("--version", action="version", version=f"inkseek {__version__}")
    commands = parser.add_subparsers(dest="command")

    serve = commands.add_parser("serve", help="run the API server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true", help="restart on source changes")
    serve.add_argument(
        "--data-dir",
        type=Path,
        help=f"where the database, originals and renders live (default: ${DATA_DIR_ENV} or ./data)",
    )

    commands.add_parser("openapi", help="print the API schema as JSON")

    recognize = commands.add_parser(
        "recognize", help="transcribe one page and print the result, bypassing store and cache"
    )
    recognize.add_argument("file", type=Path, help="a PDF or image")
    recognize.add_argument("--page", type=int, default=1, help="1-based page number (PDF)")
    recognize.add_argument(
        "--engine", metavar="SPEC", help=f"engine spec (default: {_ENGINE_HELP})"
    )

    reprocess = commands.add_parser(
        "reprocess",
        help="transcribe stored documents with the configured engine; "
        "pages it has already transcribed are skipped",
    )
    reprocess.add_argument(
        "ids", type=int, nargs="*", help="document ids (default: every document)"
    )
    reprocess.add_argument("--data-dir", type=Path)

    import_ = commands.add_parser(
        "import",
        help="store and transcribe every PDF, PNG and JPEG under a folder, as uploads do",
    )
    import_.add_argument("folder", type=Path, help="searched with its subfolders")
    import_.add_argument("--data-dir", type=Path)

    search = commands.add_parser("search", help="search the transcripts in the data directory")
    search.add_argument("query", help='words and "quoted phrases"; every term must match')
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--data-dir", type=Path)

    reindex = commands.add_parser(
        "reindex", help="rebuild the full-text index from the stored transcripts"
    )
    reindex.add_argument("--data-dir", type=Path)

    evaluate = commands.add_parser(
        "eval", help="score engines against hand-typed transcripts (CER and WER)"
    )
    evaluate.add_argument(
        "set_dir",
        type=Path,
        nargs="?",
        default=Path("eval"),
        help="directory of pages and their .txt transcripts (default: ./eval)",
    )
    evaluate.add_argument(
        "--engine",
        action="append",
        dest="engines",
        metavar="SPEC",
        help=f"claude, claude:<model> or openrouter:<model>; repeat to compare "
        f"(default: {_ENGINE_HELP})",
    )
    evaluate.add_argument(
        "--data-dir", type=Path, help="whose recognition cache to read and fill (default: ./data)"
    )
    return parser


def _configure_output() -> None:
    """Transcripts hold any Unicode; a Windows pipe defaults to a code page that cannot."""
    for stream in (sys.stdout, sys.stderr):
        if not isinstance(stream, io.TextIOWrapper):
            continue
        if stream.isatty():
            stream.reconfigure(errors="replace")
        else:
            stream.reconfigure(encoding="utf-8", errors="replace")


def run() -> int:
    """Console entry point: reads `.env` in the working directory, then runs the command.

    Variables already set in the environment keep their values. Tests call `main` and
    never see a developer's `.env`.
    """
    load_dotenv(Path(".env"))
    return main()


def main(argv: list[str] | None = None) -> int:
    _configure_output()
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        return _dispatch(args)
    except EngineSpecError as exc:
        print(f"inkseek {args.command}: {exc}", file=sys.stderr)
        return 2


def _dispatch(args: argparse.Namespace) -> int:
    if getattr(args, "data_dir", None) is not None:
        os.environ[DATA_DIR_ENV] = str(Path(args.data_dir).resolve())
    if args.command == "serve":
        import uvicorn

        settings = Settings.from_env()
        # The app builds its own engine; this one checks the spec before the server starts.
        engine = configured_engine(settings)
        print(f"data directory: {settings.data_dir}", file=sys.stderr)
        print(f"engine: {engine.id}/{engine.version}", file=sys.stderr)
        uvicorn.run(
            "inkseek.api.app:create_app",
            factory=True,
            host=args.host,
            port=args.port,
            reload=args.reload,
        )
        return 0
    if args.command == "openapi":
        from inkseek.api.app import create_app

        # The schema does not depend on stored data; build the app against a throwaway directory.
        with tempfile.TemporaryDirectory() as scratch:
            schema = create_app(Settings(data_dir=Path(scratch))).openapi()
        json.dump(schema, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0
    if args.command == "recognize":
        return recognize_page(args.file, args.page, args.engine)
    if args.command == "search":
        return search_transcripts(args.query, args.limit)
    if args.command == "reindex":
        return reindex_transcripts()
    if args.command == "reprocess":
        return reprocess_documents(args.ids)
    if args.command == "import":
        return import_folder(args.folder)
    if args.command == "eval":
        return evaluate_engines(args.set_dir, args.engines)
    build_parser().print_help()
    return 0


def configured_engine(settings: Settings, spec: str | None = None) -> "Engine":
    """The engine named by `spec`, or by the settings when no spec is given."""
    from inkseek import recognition

    return recognition.engine_from_spec(spec or settings.engine, settings.claude_model)


def _searcher() -> "tuple[Store, FtsSearcher]":
    from inkseek.search import FtsSearcher
    from inkseek.store import Store

    settings = Settings.from_env()
    engine = configured_engine(settings)
    settings.ensure_dirs()
    store = Store(settings.db_path)
    return store, FtsSearcher(store, engine.id, engine.version)


def search_transcripts(query: str, limit: int) -> int:
    store, searcher = _searcher()
    hits = searcher.search(query, limit)
    for hit in hits:
        page = store.get_page(hit.page_id)
        document = store.get_document(page.document_id) if page else None
        if page is None or document is None:
            continue
        snippet = " ".join(hit.snippet.split())
        print(f"{hit.score:6.2f}  {document.name}  p.{page.page_number}  {snippet}")
    if not hits:
        print("no matches", file=sys.stderr)
    return 0


def reindex_transcripts() -> int:
    _, searcher = _searcher()
    searcher.rebuild()
    print("index rebuilt", file=sys.stderr)
    return 0


def evaluate_engines(set_dir: Path, specs: list[str] | None) -> int:
    """Print a table per engine and a summary. Exit 1 if any page failed, 2 on bad input."""
    from inkseek import evaluate
    from inkseek.cache import Cache

    settings = Settings.from_env()
    try:
        samples = evaluate.load_set(set_dir)
        engines = [configured_engine(settings, spec) for spec in specs or [settings.engine]]
    except ValueError as exc:
        print(f"inkseek eval: {exc}", file=sys.stderr)
        return 2
    if not samples:
        print(f"inkseek eval: no transcripts (*.txt) in {set_dir}", file=sys.stderr)
        return 2
    pages = evaluate.render_samples(samples, settings.render_dpi)
    cache = Cache(settings.cache_dir)
    reports = [
        (f"{engine.id}/{engine.version}", evaluate.evaluate(engine, pages, cache))
        for engine in engines
    ]
    for label, results in reports:
        print(evaluate.format_pages(label, results))
        print()
    print(evaluate.format_summary(reports))
    failed = any(result.score is None for _, results in reports for result in results)
    return 1 if failed else 0


def reprocess_documents(ids: list[int]) -> int:
    """Run documents through processing again with the configured engine.

    Pages that engine has already transcribed are skipped, and cached results are free,
    so only pages it has never seen cost anything. Exit 1 if a document fails, 2 for an
    unknown id.
    """
    from inkseek.processing import process_document
    from inkseek.store import Store

    settings = Settings.from_env()
    engine = configured_engine(settings)
    settings.ensure_dirs()
    store = Store(settings.db_path)
    if ids:
        found = {document_id: store.get_document(document_id) for document_id in ids}
        unknown = [str(document_id) for document_id, row in found.items() if row is None]
        if unknown:
            print(f"inkseek reprocess: no document {', '.join(unknown)}", file=sys.stderr)
            return 2
        targets = [row for row in found.values() if row is not None]
    else:
        targets = store.list_documents()
    print(f"engine: {engine.id}/{engine.version}", file=sys.stderr)
    failed = 0
    for document in targets:
        if document.status in ("queued", "processing"):
            # The server's processing thread owns it until it is done.
            print(f"{document.id:>4}  skipped   {document.name} ({document.status})")
            continue
        result = process_document(store, settings, engine, document.id)
        note = f"  {result.error}" if result.error else ""
        print(f"{result.id:>4}  {result.status:<8}  {result.name}{note}")
        failed += result.status == "failed"
    return 1 if failed else 0


def import_folder(folder: Path) -> int:
    """Upload each file under `folder` and process it at once with the configured engine.

    Files already stored are reported and left as they are, as a repeated upload is.
    Exit 1 if a file is rejected or a document fails, 2 if there is nothing to import.
    """
    from inkseek import documents
    from inkseek.processing import process_document
    from inkseek.store import Store

    settings = Settings.from_env()
    engine = configured_engine(settings)
    if not folder.is_dir():
        print(f"inkseek import: {folder} is not a folder", file=sys.stderr)
        return 2
    files = documents.importable_files(folder)
    if not files:
        print(f"inkseek import: no PDF, PNG or JPEG files under {folder}", file=sys.stderr)
        return 2
    settings.ensure_dirs()
    store = Store(settings.db_path)
    print(f"engine: {engine.id}/{engine.version}", file=sys.stderr)
    failed = 0
    for path in files:
        shown = path.relative_to(folder).as_posix()
        try:
            document = documents.accept_upload(
                store, settings, filename=path.name, data=path.read_bytes()
            )
        except documents.AlreadyExists as exc:
            existing = exc.document
            stored = f"stored as {existing.name}, {existing.status}"
            print(f"{existing.id:>4}  {'exists':<8}  {shown}  ({stored})")
            continue
        except (documents.UnsupportedMediaType, OSError) as exc:
            print(f"{'-':>4}  {'rejected':<8}  {shown}  {exc}")
            failed += 1
            continue
        result = process_document(store, settings, engine, document.id)
        note = f"  {result.error}" if result.error else ""
        print(f"{result.id:>4}  {result.status:<8}  {shown}{note}")
        failed += result.status == "failed"
    return 1 if failed else 0


def recognize_page(file: Path, page_number: int, spec: str | None) -> int:
    """Render one page and run it through the engine, bypassing store and cache."""
    from inkseek import documents, render

    settings = Settings.from_env()
    engine = configured_engine(settings, spec)
    media_type = documents.sniff_media_type(file.read_bytes())
    pages = render.render(file, media_type, dpi=settings.render_dpi)
    rendered = next((page for page in pages if page.page_number == page_number), None)
    if rendered is None:
        print(f"{file} has no page {page_number}", file=sys.stderr)
        return 1
    print(
        f"{rendered.width}x{rendered.height} px, engine {engine.id}/{engine.version}",
        file=sys.stderr,
    )
    transcript = engine.recognize(rendered.png)
    print(transcript.text)
    return 0
