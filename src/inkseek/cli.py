"""Command-line entry point."""

import argparse

from inkseek import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inkseek")
    parser.add_argument("--version", action="version", version=f"inkseek {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
