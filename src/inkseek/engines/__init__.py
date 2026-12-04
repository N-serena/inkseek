"""Recognition engines turn a page image into a transcript. See docs/DESIGN.md section 9."""

from dataclasses import dataclass
from typing import Protocol


class RecognitionError(Exception):
    """The engine could not produce a transcript for this page."""


@dataclass(frozen=True)
class Span:
    """A piece of text and its box as fractions of the page size, 0..1."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class Transcript:
    text: str  # whole page, one line per \n
    engine: str
    engine_version: str
    spans: tuple[Span, ...] = ()


class Engine(Protocol):
    id: str  # short and path-safe, e.g. "claude"
    version: str  # path-safe; changes whenever results would change (model, prompt)

    def recognize(self, png: bytes) -> Transcript: ...
