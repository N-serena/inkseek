"""INKSEEK_ENGINE picks the engine for the app and the CLI; `reprocess` fills in its transcripts."""

from pathlib import Path

import pytest

from inkseek import cli, documents, recognition
from inkseek.api.app import create_app
from inkseek.config import ENGINE_ENV, Settings
from inkseek.processing import process_document
from inkseek.recognition import ChatEngine, Engine
from inkseek.store import Store
from tests.conftest import FakeEngine, make_pdf, make_png


class OtherEngine(FakeEngine):
    id = "other"
    version = "2"


class Returning:
    """Stands in for recognition.engine_from_spec and records the specs it was given."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.specs: list[str] = []

    def __call__(self, spec: str, default_model: str) -> Engine:
        self.specs.append(spec)
        return self.engine


@pytest.fixture
def cli_env(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """The CLI reads its settings from the environment; point it at the test data."""
    monkeypatch.setenv("INKSEEK_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("INKSEEK_RENDER_DPI", str(settings.render_dpi))
    return settings


def test_settings_read_the_engine_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENGINE_ENV, raising=False)
    assert Settings.from_env().engine == "claude"
    monkeypatch.setenv(ENGINE_ENV, "openrouter:qwen/qwen3.5-9b")
    assert Settings.from_env().engine == "openrouter:qwen/qwen3.5-9b"


def test_the_app_uses_the_configured_engine(settings: Settings) -> None:
    app = create_app(Settings(data_dir=settings.data_dir, engine="openrouter:qwen/qwen3.5-9b"))
    engine = app.state.engine
    assert isinstance(engine, ChatEngine)
    assert (engine.id, engine.version) == ("openrouter", "qwen_qwen3.5-9b-p1")


def test_serve_refuses_an_unknown_engine_before_starting(
    cli_env: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import uvicorn

    def must_not_run(*args: object, **kwargs: object) -> None:
        raise AssertionError("the server started")

    monkeypatch.setattr(uvicorn, "run", must_not_run)
    monkeypatch.setenv(ENGINE_ENV, "tesseract")

    assert cli.main(["serve"]) == 2
    assert "inkseek serve: unknown engine 'tesseract'" in capsys.readouterr().err


def test_reprocess_adds_the_configured_engines_transcripts_once(
    cli_env: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = Store(cli_env.db_path)
    document = documents.accept_upload(
        store, cli_env, filename="notes.pdf", data=make_pdf(["one", "two"])
    )
    process_document(store, cli_env, FakeEngine(), document.id)
    other = OtherEngine()
    monkeypatch.setattr(recognition, "engine_from_spec", Returning(other))

    assert cli.main(["reprocess"]) == 0
    assert other.calls == 2
    for page in store.list_pages(document.id):
        assert store.get_transcript(page.id, "other", "2") is not None
        assert store.get_transcript(page.id, "fake", "1") is not None  # the old ones stay
    assert "ready     notes.pdf" in capsys.readouterr().out

    assert cli.main(["reprocess", str(document.id)]) == 0
    assert other.calls == 2  # nothing left to transcribe


def test_reprocess_skips_documents_the_server_is_working_on(
    cli_env: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = Store(cli_env.db_path)
    queued = documents.accept_upload(store, cli_env, filename="new.png", data=make_png())
    other = OtherEngine()
    monkeypatch.setattr(recognition, "engine_from_spec", Returning(other))

    assert cli.main(["reprocess"]) == 0
    assert other.calls == 0
    assert "skipped   new.png (queued)" in capsys.readouterr().out
    assert store.get_document(queued.id) is not None


def test_reprocess_rejects_unknown_ids(
    cli_env: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(recognition, "engine_from_spec", Returning(OtherEngine()))
    assert cli.main(["reprocess", "41", "42"]) == 2
    assert "no document 41, 42" in capsys.readouterr().err


def test_recognize_takes_an_engine_spec(
    tmp_path: Path,
    cli_env: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    page = tmp_path / "page.png"
    page.write_bytes(make_png())
    builder = Returning(OtherEngine())
    monkeypatch.setattr(recognition, "engine_from_spec", builder)

    assert cli.main(["recognize", str(page), "--engine", "openrouter:qwen/qwen3.5-9b"]) == 0

    assert builder.specs == ["openrouter:qwen/qwen3.5-9b"]
    captured = capsys.readouterr()
    assert "second line" in captured.out
    assert "engine other/2" in captured.err
