"""Recognition: a page image in, a transcript out. See docs/DESIGN.md section 9.

The `Engine` protocol is the seam. `ClaudeEngine` calls the Claude API; `ChatEngine` calls
any vision model behind an OpenAI-compatible chat completions endpoint (OpenRouter now,
a local Ollama server later).
"""

import base64
import io
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Protocol

import anthropic
from PIL import Image
from pydantic import BaseModel, ValidationError

from inkseek.config import EngineSpecError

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


CHAT_PROMPT_VERSION = "1"  # bump when CHAT_SYSTEM or the request shape changes
CHAT_FORMAT = (
    "Reply with the transcript only, one line of output per line of handwriting, "
    "with no commentary and no code fences."
)
CHAT_SYSTEM = f"{SYSTEM}\n\n{CHAT_FORMAT}"
CHAT_TIMEOUT_S = 300  # a local model on a CPU can take minutes per page
RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
RETRY_DELAYS_S = (2.0, 8.0, 30.0)  # waits before the second, third and fourth attempt
_PATH_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


@dataclass(frozen=True)
class ChatProvider:
    """A server that speaks the OpenAI chat completions format."""

    name: str  # the engine id, and the prefix in an engine spec
    base_url: str
    key_env: str  # environment variable holding the API key
    extra: Mapping[str, object] = field(default_factory=dict[str, object])  # added to each request


OPENROUTER = ChatProvider(
    name="openrouter",
    base_url="https://openrouter.ai/api/v1",
    key_env="OPENROUTER_API_KEY",
    # Route only to providers that keep no data and do not train on it.
    extra={"provider": {"data_collection": "deny", "zdr": True}},
)
CHAT_PROVIDERS = {provider.name: provider for provider in (OPENROUTER,)}

Post = Callable[[str, Mapping[str, str], bytes], tuple[int, bytes]]


def post_json(url: str, headers: Mapping[str, str], body: bytes) -> tuple[int, bytes]:
    """POST and return the status and body; an HTTP error status is returned, not raised."""
    request = urllib.request.Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=CHAT_TIMEOUT_S) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except OSError as exc:  # unreachable host, refused connection, timeout
        raise RecognitionError(f"could not reach {url}: {exc}") from exc


class _ChatErrorMetadata(BaseModel):
    raw: object = None  # the upstream provider's own error, text or JSON
    provider_name: str | None = None


class _ChatError(BaseModel):
    message: str = ""
    metadata: _ChatErrorMetadata | None = None

    def describe(self) -> str:
        """The upstream reason when there is one; OpenRouter's own message is generic."""
        meta = self.metadata
        if meta is None or meta.raw is None:
            return self.message or "no message"
        raw = meta.raw if isinstance(meta.raw, str) else json.dumps(meta.raw)
        source = f"{meta.provider_name}: " if meta.provider_name else ""
        return f"{source}{raw}"


class _ChatMessage(BaseModel):
    content: str | None = None


class _ChatChoice(BaseModel):
    message: _ChatMessage = _ChatMessage()
    finish_reason: str | None = None
    error: _ChatError | None = None


class _ChatUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost: float | None = None


class _ChatReply(BaseModel):
    choices: list[_ChatChoice] = []
    usage: _ChatUsage = _ChatUsage()
    error: _ChatError | None = None


class ChatEngine:
    def __init__(
        self,
        provider: ChatProvider,
        model: str,
        post: Post = post_json,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.provider = provider
        self.model = model
        self.id = provider.name
        self.version = f"{_PATH_UNSAFE.sub('_', model)}-p{CHAT_PROMPT_VERSION}"
        self._post = post
        self._sleep = sleep

    def recognize(self, png: bytes) -> Transcript:
        name = self.provider.name
        key = os.environ.get(self.provider.key_env)
        if not key:
            raise RecognitionError(f"{self.provider.key_env} is not set")
        data = base64.b64encode(fit(png, MAX_EDGE)).decode("ascii")
        body: dict[str, object] = {
            "model": self.model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": CHAT_SYSTEM},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Transcribe this page."},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{data}"},
                        },
                    ],
                },
            ],
            **self.provider.extra,
        }
        reply = self._complete(key, body)
        if not reply.choices:
            raise RecognitionError(f"{name} returned no choices")
        choice = reply.choices[0]
        usage = reply.usage
        log.info(
            "%s %s: %s input tokens, %s output tokens, cost %s, finish %s",
            name,
            self.model,
            usage.prompt_tokens,
            usage.completion_tokens,
            usage.cost,
            choice.finish_reason,
        )
        if choice.error is not None:
            raise RecognitionError(f"{name}: {choice.error.describe()}")
        if choice.finish_reason == "length":
            raise RecognitionError(f"transcript cut off at {MAX_OUTPUT_TOKENS} output tokens")
        if choice.finish_reason == "content_filter":
            raise RecognitionError("the model declined to transcribe this page")
        lines = [line.strip() for line in _strip_fences(choice.message.content or "")]
        return Transcript(
            text="\n".join(lines).strip("\n"), engine=self.id, engine_version=self.version
        )

    def _complete(self, key: str, body: Mapping[str, object]) -> _ChatReply:
        """Send the request, retrying rate limits and server errors after short waits."""
        url = f"{self.provider.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload = json.dumps(body).encode("utf-8")
        attempt = 0
        while True:
            status, raw = self._post(url, headers, payload)
            if status not in RETRY_STATUSES or attempt == len(RETRY_DELAYS_S):
                return self._parse(status, raw)
            delay = RETRY_DELAYS_S[attempt]
            attempt += 1
            log.warning(
                "%s returned %s (%s); retrying in %.0f s", self.id, status, _snippet(raw), delay
            )
            self._sleep(delay)

    def _parse(self, status: int, raw: bytes) -> _ChatReply:
        name = self.provider.name
        try:
            reply = _ChatReply.model_validate_json(raw)
        except ValidationError:
            raise RecognitionError(f"{name} returned {status}: {_snippet(raw)}") from None
        if status != 200 or reply.error is not None:
            message = reply.error.describe() if reply.error is not None else _snippet(raw)
            if status == 404 and self.provider.extra:
                message += " (unknown model, or no provider meets the privacy settings)"
            raise RecognitionError(f"{name} returned {status}: {message}")
        return reply


def _strip_fences(text: str) -> list[str]:
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return lines


def _snippet(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace").strip()[:200] or "empty body"


def engine_from_spec(spec: str, default_model: str = DEFAULT_MODEL) -> Engine:
    """Build an engine from `claude`, `claude:<model>` or `<provider>:<model>`."""
    name, _, option = spec.partition(":")
    if name == ClaudeEngine.id:
        return ClaudeEngine(option or default_model)
    provider = CHAT_PROVIDERS.get(name)
    if provider is not None:
        if not option:
            raise EngineSpecError(f"{name} needs a model: {name}:<model>")
        return ChatEngine(provider, option)
    known = ", ".join([ClaudeEngine.id, *CHAT_PROVIDERS])
    raise EngineSpecError(f"unknown engine {name!r}; known engines: {known}")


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
