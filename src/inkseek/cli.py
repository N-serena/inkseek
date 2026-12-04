"""Command-line entry point."""

import argparse
import json
import sys

from inkseek import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inkseek")
    parser.add_argument("--version", action="version", version=f"inkseek {__version__}")
    commands = parser.add_subparsers(dest="command")

    serve = commands.add_parser("serve", help="run the API server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true", help="restart on source changes")

    commands.add_parser("openapi", help="print the API schema as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "serve":
        import uvicorn

        uvicorn.run("inkseek.api.app:app", host=args.host, port=args.port, reload=args.reload)
        return 0
    if args.command == "openapi":
        from inkseek.api.app import app

        json.dump(app.openapi(), sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0
    build_parser().print_help()
    return 0
