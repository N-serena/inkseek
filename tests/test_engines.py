"""The Claude engine against a stub client: request shape, image size, outcomes."""

import base64
import io
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest
from PIL import Image

from inkseek.engines import RecognitionError
from inkseek.engines.claude import MAX_EDGE, ClaudeEngine, PageTranscript, fit
from tests.conftest import make_png


class StubMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    def parse(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return self.response


def stub_engine(
    lines: list[str] | None = None, stop_reason: str = "end_turn"
) -> tuple[ClaudeEngine, StubMessages]:
    response = SimpleNamespace(
        model="claude-opus-5-5",
        stop_reason=stop_reason,
        parsed_output=PageTranscript(lines=lines) if lines is not None else None,
        usage=SimpleNamespace(input_tokens=1500, output_tokens=200),
    )
    messages = StubMessages(response)
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return ClaudeEngine(client=cast(anthropic.Anthropic, client)), messages


def test_recognize_sends_the_png_and_joins_the_lines() -> None:
    engine, messages = stub_engine(["  F = m a ", "[diagram: free body]"])

    transcript = engine.recognize(make_png())

    assert transcript.text == "F = m a\n[diagram: free body]"
    assert transcript.engine == "claude"
    assert transcript.engine_version == "claude-opus-5-5-p1"
    assert messages.kwargs["model"] == "claude-opus-5-5"
    assert messages.kwargs["output_format"] is PageTranscript
    assert messages.kwargs["fallbacks"] == "default"
    image_block, text_block = messages.kwargs["messages"][0]["content"]
    assert image_block["source"]["media_type"] == "image/png"
    assert base64.b64decode(image_block["source"]["data"]) == make_png()
    assert text_block["type"] == "text"


def test_oversized_page_is_scaled_down_before_sending() -> None:
    engine, messages = stub_engine([])
    tall = make_png(width=1000, height=4000)

    engine.recognize(tall)

    sent = base64.b64decode(messages.kwargs["messages"][0]["content"][0]["source"]["data"])
    with Image.open(io.BytesIO(sent)) as image:
        assert image.size == (392, MAX_EDGE)


def test_fit_leaves_small_images_untouched() -> None:
    png = make_png(width=MAX_EDGE, height=100)
    assert fit(png, MAX_EDGE) is png


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_refusal_and_truncation_are_errors(stop_reason: str) -> None:
    engine, _ = stub_engine(["x"], stop_reason=stop_reason)
    with pytest.raises(RecognitionError):
        engine.recognize(make_png())


def test_missing_structured_output_is_an_error() -> None:
    engine, _ = stub_engine(None)
    with pytest.raises(RecognitionError):
        engine.recognize(make_png())


def test_client_is_built_lazily() -> None:
    engine = ClaudeEngine()
    assert engine.version == "claude-opus-5-5-p1"
    assert engine._client is None  # pyright: ignore[reportPrivateUsage]
