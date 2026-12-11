"""`inkseek import <folder>` stores and transcribes files the way an upload does."""

from pathlib import Path

import pytest

from inkseek import cli, recognition
from inkseek.config import Settings
from inkseek.store import Store
from tests.conftest import FakeEngine, Returning, make_pdf, make_png


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeEngine:
    engine = FakeEngine()
    monkeypatch.setattr(recognition, "engine_from_spec", Returning(engine))
    return engine


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "exports"
    (folder / "biology").mkdir(parents=True)
    (folder / "algebra.pdf").write_bytes(make_pdf(["one", "two"]))
    (folder / "biology" / "Cell.PNG").write_bytes(make_png())
    (folder / "notes.txt").write_text("not a page")
    return folder


def test_import_stores_and_transcribes_every_page_under_the_folder(
    cli_env: Settings, fake: FakeEngine, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["import", str(folder)]) == 0

    store = Store(cli_env.db_path)
    stored = {document.name: document for document in store.list_documents()}
    assert set(stored) == {"algebra.pdf", "Cell.PNG"}
    assert all(document.status == "ready" for document in stored.values())
    assert fake.calls == 3
    for page in store.list_pages(stored["algebra.pdf"].id):
        assert store.get_transcript(page.id, "fake", "1") is not None
    out = capsys.readouterr().out
    assert "ready     algebra.pdf" in out
    assert "ready     biology/Cell.PNG" in out
    assert "notes.txt" not in out


def test_import_again_leaves_stored_files_alone(
    cli_env: Settings, fake: FakeEngine, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["import", str(folder)]) == 0
    capsys.readouterr()

    assert cli.main(["import", str(folder)]) == 0

    assert fake.calls == 3
    assert len(Store(cli_env.db_path).list_documents()) == 2
    assert "exists    algebra.pdf  (stored as algebra.pdf, ready)" in capsys.readouterr().out


def test_import_rejects_a_file_whose_bytes_are_not_a_page_and_goes_on(
    cli_env: Settings, fake: FakeEngine, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "broken.pdf").write_bytes(b"not a pdf")

    assert cli.main(["import", str(folder)]) == 1

    assert len(Store(cli_env.db_path).list_documents()) == 2
    assert "rejected  broken.pdf  expected a PDF, PNG or JPEG file" in capsys.readouterr().out


def test_import_reports_a_failed_document(
    cli_env: Settings, monkeypatch: pytest.MonkeyPatch, folder: Path
) -> None:
    monkeypatch.setattr(recognition, "engine_from_spec", Returning(FakeEngine(fail_calls={1})))

    assert cli.main(["import", str(folder)]) == 1

    statuses = {d.name: d.status for d in Store(cli_env.db_path).list_documents()}
    assert statuses == {"algebra.pdf": "failed", "Cell.PNG": "ready"}


def test_import_needs_a_folder_with_pages(
    tmp_path: Path, cli_env: Settings, fake: FakeEngine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["import", str(tmp_path / "missing")]) == 2
    assert "is not a folder" in capsys.readouterr().err

    empty = tmp_path / "empty"
    empty.mkdir()
    assert cli.main(["import", str(empty)]) == 2
    assert "no PDF, PNG or JPEG files under" in capsys.readouterr().err
