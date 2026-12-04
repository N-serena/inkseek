"""Command-line entry point."""

import argparse
import json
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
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
    build_parser().print_help()
    return 0
