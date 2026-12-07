"""Recognition: a page image in, a transcript out. See docs/DESIGN.md section 9.

The `Engine` protocol is the seam; `ClaudeEngine` is the first implementation.
"""

import base64
import io
import logging
from dataclasses import dataclass
from typing import Protocol

import anthropic
from PIL import Image
from pydantic import BaseModel

log = logging.getLogger(__name__)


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


DEFAULT_MODEL = "claude-opus-5-5"
PROMPT_VERSION = "1"  # bump when the prompt, effort or output shape changes
MAX_EDGE = 1568  # the API scales larger images down to this before counting tokens
EFFORT = "low"
MAX_OUTPUT_TOKENS = 8192

SYSTEM = """You transcribe one page of handwritten school notes from an image.

Return every line of handwriting in reading order, one entry per line, exactly as written:
keep abbreviations, misspellings and the writer's own symbols. Transcribe formulas as plain
text where possible. Describe diagrams, drawings, tables and anything that cannot be written
as text in square brackets, for example [diagram: circuit with two resistors in series].
Write [?] for a word you cannot read. Return no lines for a blank page."""


class PageTranscript(BaseModel):
    lines: list[str]


class ClaudeEngine:
    id = "claude"

    def __init__(
        self, model: str = DEFAULT_MODEL, client: anthropic.Anthropic | None = None
    ) -> None:
        self.model = model
        self.version = f"{model}-p{PROMPT_VERSION}"
        self._client = client

    @property
    def client(self) -> anthropic.Anthropic:
        # Built on first use, so the app starts without credentials and the first page
        # reports the SDK's own error.
        if self._client is None:
            self._client = anthropic.Anthropic()
        return self._client

    def recognize(self, png: bytes) -> Transcript:
        data = base64.b64encode(fit(png, MAX_EDGE)).decode("ascii")
        message = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=MAX_OUTPUT_TOKENS,
            system=SYSTEM,
            output_config={"effort": EFFORT},
            output_format=PageTranscript,
            # A safety refusal is retried server-side on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {"type": "base64", "media_type": "image/png", "data": data},
                        },
                        {"type": "text", "text": "Transcribe this page."},
                    ],
                }
            ],
        )
        usage = message.usage
        log.info(
            "%s: %s input tokens, %s output tokens, stop %s",
            message.model,
            usage.input_tokens,
            usage.output_tokens,
            message.stop_reason,
        )
        if message.stop_reason == "refusal":
            raise RecognitionError("the model declined to transcribe this page")
        if message.stop_reason == "max_tokens":
            raise RecognitionError(f"transcript cut off at {MAX_OUTPUT_TOKENS} output tokens")
        parsed = message.parsed_output
        if parsed is None:
            raise RecognitionError("the response carried no structured transcript")
        text = "\n".join(line.strip() for line in parsed.lines)
        return Transcript(text=text, engine=self.id, engine_version=self.version)


def engine_from_spec(spec: str, default_model: str = DEFAULT_MODEL) -> Engine:
    """Build an engine from `claude` or `claude:<model>`."""
    name, _, option = spec.partition(":")
    if name == ClaudeEngine.id:
        return ClaudeEngine(option or default_model)
    raise ValueError(f"unknown engine {name!r}; known engines: claude")


def fit(png: bytes, max_edge: int) -> bytes:
    """Scale the image down so its longer side is at most max_edge pixels."""
    with Image.open(io.BytesIO(png)) as image:
        width, height = image.size
        longest = max(width, height)
        if longest <= max_edge:
            return png
        scale = max_edge / longest
        resized = image.resize(
            (round(width * scale), round(height * scale)), Image.Resampling.LANCZOS
        )
    buffer = io.BytesIO()
    resized.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
