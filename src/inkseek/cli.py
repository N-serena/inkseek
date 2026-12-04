"""Command-line entry point."""

import argparse
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from inkseek import __version__
from inkseek.config import DATA_DIR_ENV, Settings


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
        "recognize", help="transcribe one page with the Claude engine and print the result"
    )
    recognize.add_argument("file", type=Path, help="a PDF or image")
    recognize.add_argument("--page", type=int, default=1, help="1-based page number (PDF)")
    recognize.add_argument(
        "--model", help="model id (default: $INKSEEK_CLAUDE_MODEL or the built-in default)"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if args.command == "serve":
        import uvicorn

        if args.data_dir is not None:
            os.environ[DATA_DIR_ENV] = str(Path(args.data_dir).resolve())
        print(f"data directory: {Settings.from_env().data_dir}", file=sys.stderr)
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
        return recognize_page(args.file, args.page, args.model)
    build_parser().print_help()
    return 0


def recognize_page(file: Path, page_number: int, model: str | None) -> int:
    """Render one page and run it through the engine, bypassing store and cache."""
    from inkseek import documents, render
    from inkseek.engines.claude import ClaudeEngine

    settings = Settings.from_env()
    media_type = documents.sniff_media_type(file.read_bytes())
    pages = render.render(file, media_type, dpi=settings.render_dpi)
    rendered = next((page for page in pages if page.page_number == page_number), None)
    if rendered is None:
        print(f"{file} has no page {page_number}", file=sys.stderr)
        return 1
    engine = ClaudeEngine(model or settings.claude_model)
    print(f"{rendered.width}x{rendered.height} px, engine {engine.version}", file=sys.stderr)
    transcript = engine.recognize(rendered.png)
    print(transcript.text)
    return 0
