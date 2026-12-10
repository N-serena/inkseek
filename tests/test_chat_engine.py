"""The chat completions engine against a stub transport and a local HTTP server."""

import base64
import json
import threading
from collections.abc import Iterator, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from inkseek import recognition
from inkseek.cache import Cache
from inkseek.recognition import (
    CHAT_SYSTEM,
    OPENROUTER,
    ChatEngine,
    RecognitionError,
    engine_from_spec,
    post_json,
)
from tests.conftest import make_png

MODEL = "qwen/qwen3-vl-8b-instruct"


def chat_reply(content: str | None, finish_reason: str = "stop") -> bytes:
    return json.dumps(
        {
            "choices": [
                {
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": {"prompt_tokens": 2700, "completion_tokens": 150, "cost": 0.0008},
        }
    ).encode()


class StubPost:
    """Records the request and answers with a fixed status and body."""

    def __init__(self, status: int, raw: bytes) -> None:
        self.status = status
        self.raw = raw
        self.calls = 0
        self.url = ""
        self.headers: dict[str, str] = {}
        self.body: Any = None

    def __call__(self, url: str, headers: Mapping[str, str], body: bytes) -> tuple[int, bytes]:
        self.calls += 1
        self.url = url
        self.headers = dict(headers)
        self.body = json.loads(body)
        return self.status, self.raw


@pytest.fixture(autouse=True)
def api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(OPENROUTER.key_env, "test-key")


def engine_answering(status: int, raw: bytes) -> tuple[ChatEngine, StubPost]:
    post = StubPost(status, raw)
    return ChatEngine(OPENROUTER, MODEL, post=post), post


def test_recognize_sends_the_page_with_the_privacy_settings() -> None:
    engine, post = engine_answering(200, chat_reply("```\n  F = m a \n\n[diagram: forces]\n```"))

    transcript = engine.recognize(make_png())

    assert transcript.text == "F = m a\n\n[diagram: forces]"
    assert (transcript.engine, transcript.engine_version) == (
        "openrouter",
        "qwen_qwen3-vl-8b-instruct-p1",
    )
    assert post.url == "https://openrouter.ai/api/v1/chat/completions"
    assert post.headers["Authorization"] == "Bearer test-key"
    assert post.body["model"] == MODEL
    assert post.body["provider"] == {"data_collection": "deny", "zdr": True}
    system, user = post.body["messages"]
    assert system == {"role": "system", "content": CHAT_SYSTEM}
    text, image = user["content"]
    assert text["type"] == "text"
    prefix, data = image["image_url"]["url"].split(",", 1)
    assert prefix == "data:image/png;base64"
    assert base64.b64decode(data) == make_png()


def test_a_blank_page_is_an_empty_transcript() -> None:
    engine, _ = engine_answering(200, chat_reply(None))
    assert engine.recognize(make_png()).text == ""


def test_version_is_a_usable_cache_path(tmp_path: Path) -> None:
    engine, _ = engine_answering(200, chat_reply("alpha"))
    cache = Cache(tmp_path)

    cache.put(engine, "abc", engine.recognize(make_png()))

    cached = cache.get(engine, "abc")
    assert cached is not None and cached.text == "alpha"


def test_missing_key_fails_before_any_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(OPENROUTER.key_env)
    engine, post = engine_answering(200, chat_reply("alpha"))

    with pytest.raises(RecognitionError, match="OPENROUTER_API_KEY is not set"):
        engine.recognize(make_png())
    assert post.calls == 0


@pytest.mark.parametrize(
    ("status", "raw", "message"),
    [
        (404, b'{"error": {"code": 404, "message": "No endpoints found"}}', "privacy settings"),
        (401, b'{"error": {"code": 401, "message": "User not found."}}', "401: User not found"),
        (502, b"<html>Bad gateway</html>", "502: <html>Bad gateway"),
        (200, b'{"choices": [{"error": {"message": "provider crashed"}}]}', "provider crashed"),
        (200, b'{"choices": []}', "no choices"),
        (200, chat_reply("x" * 10, finish_reason="length"), "cut off"),
        (200, chat_reply(None, finish_reason="content_filter"), "declined"),
    ],
)
def test_failures_are_recognition_errors(status: int, raw: bytes, message: str) -> None:
    engine, _ = engine_answering(status, raw)
    with pytest.raises(RecognitionError, match=message):
        engine.recognize(make_png())


def test_engine_from_spec_builds_chat_engines() -> None:
    engine = engine_from_spec(f"openrouter:{MODEL}")
    assert isinstance(engine, ChatEngine)
    assert (engine.id, engine.model) == ("openrouter", MODEL)

    with pytest.raises(ValueError, match="needs a model"):
        engine_from_spec("openrouter")
    with pytest.raises(ValueError, match="known engines: claude, openrouter"):
        engine_from_spec("tesseract")


class Handler(BaseHTTPRequestHandler):
    """Echoes the request body on /ok and answers 404 with a JSON error anywhere else."""

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/ok":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error": {"message": "nope"}}')

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_post_json_returns_success_and_error_statuses(server: str) -> None:
    assert post_json(f"{server}/ok", {}, b"hello") == (200, b"hello")
    assert post_json(f"{server}/missing", {}, b"") == (404, b'{"error": {"message": "nope"}}')


def test_post_json_reports_an_unreachable_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recognition, "CHAT_TIMEOUT_S", 2)
    with pytest.raises(RecognitionError, match="could not reach"):
        post_json("http://127.0.0.1:9/", {}, b"")  # port 9 (discard) is closed locally
