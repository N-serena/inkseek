import io
import sys
from pathlib import Path

import pytest

from inkseek import cli, documents, processing
from inkseek.config import ENGINE_ENV, Settings
from inkseek.search import (
    FtsSearcher,
    Hit,
    Term,
    fuzzy_expression,
    parse_terms,
    snippet,
    strict_expression,
)
from inkseek.store import Store
from tests.conftest import FakeEngine, make_pdf

PAGES = {
    1: "Eigenvalues and eigenvectors\nAv = λv for a square matrix A",
    2: "Newton's second law\nF = m a\n[diagram: block on an incline]",
    3: "Photosynthesis turns light into chemical energy\n6CO2 + 6H2O -> C6H12O6 + 6O2",
}


@pytest.fixture
def searcher(store: Store) -> FtsSearcher:
    document = store.insert_document(
        name="notes.pdf", content_hash="n", media_type="application/pdf", original_path="o/n"
    )
    for number, text in PAGES.items():
        page = store.upsert_page(
            document_id=document.id,
            page_number=number,
            content_hash=f"h{number}",
            image_path=f"renders/h{number}.png",
            width=10,
            height=10,
            status="ready",
        )
        store.upsert_transcript(page_id=page.id, engine="fake", engine_version="1", text=text)
    return FtsSearcher(store, "fake", "1")


def page_numbers(store: Store, hits: list[Hit]) -> list[int]:
    numbers: list[int] = []
    for hit in hits:
        page = store.get_page(hit.page_id)
        assert page is not None
        numbers.append(page.page_number)
    return numbers


def test_keyword_finds_its_page(store: Store, searcher: FtsSearcher) -> None:
    hits = searcher.search("eigenvector", 10)
    assert page_numbers(store, hits) == [1]
    assert "eigenvectors" in hits[0].snippet
    assert hits[0].score > 0


def test_phrase_must_match_in_order(store: Store, searcher: FtsSearcher) -> None:
    assert page_numbers(store, searcher.search('"second law"', 10)) == [2]
    assert searcher.search('"law second"', 10) == []


def test_every_term_must_match(store: Store, searcher: FtsSearcher) -> None:
    assert page_numbers(store, searcher.search("energy light", 10)) == [3]
    assert searcher.search("energy eigenvalues", 10) == []


def test_misspelled_keyword_still_finds_the_page(store: Store, searcher: FtsSearcher) -> None:
    hits = searcher.search("photosynthesys", 10)
    assert page_numbers(store, hits)[0] == 3


def test_search_is_case_insensitive_and_limited(store: Store, searcher: FtsSearcher) -> None:
    assert page_numbers(store, searcher.search("NEWTON", 10)) == [2]
    assert searcher.search("6", 10) == []  # shorter than a trigram: nothing to match


def test_only_the_active_engine_version_is_searched(store: Store, searcher: FtsSearcher) -> None:
    (page,) = [p for p in store.list_pages(1) if p.page_number == 1]
    store.upsert_transcript(page_id=page.id, engine="fake", engine_version="2", text="unrelated")
    assert page_numbers(store, searcher.search("eigenvalues", 10)) == [1]
    assert FtsSearcher(store, "fake", "2").search("eigenvalues", 10) == []


def test_index_follows_transcript_updates_and_rebuild(store: Store, searcher: FtsSearcher) -> None:
    (page,) = [p for p in store.list_pages(1) if p.page_number == 2]
    store.upsert_transcript(page_id=page.id, engine="fake", engine_version="1", text="replaced")
    assert searcher.search("newton", 10) == []
    assert page_numbers(store, searcher.search("replaced", 10)) == [2]

    searcher.rebuild()
    assert page_numbers(store, searcher.search("replaced", 10)) == [2]
    assert searcher.search("newton", 10) == []


def test_query_parsing() -> None:
    terms = parse_terms(' "second law"  F  energy ')
    assert terms == [Term("second law", phrase=True), Term("energy", phrase=False)]
    assert strict_expression(terms) == '"second law" AND "energy"'
    assert fuzzy_expression(terms) == '"second law" AND ("ene" OR "erg" OR "ner" OR "rgy")'
    assert strict_expression([Term('say "hi"', phrase=False)]) == '"say ""hi"""'


def test_snippet_is_a_window_around_the_first_match() -> None:
    text = "a" * 100 + " \x01hit\x02 " + "b" * 100
    window = snippet(text)
    assert window.startswith("...aaa") and window.endswith("bbb...")
    assert " hit " in window
    assert "\x01" not in window and len(window) < 130
    assert snippet("short \x01hit\x02 text") == "short hit text"
    assert snippet("no markers\nat all") == "no markers at all"


def test_processed_documents_are_searchable(store: Store, settings: Settings) -> None:
    document = documents.accept_upload(
        store, settings, filename="two.pdf", data=make_pdf(["a", "b"])
    )
    processing.process_document(store, settings, FakeEngine(), document.id)
    hits = FtsSearcher(store, "fake", "1").search("second line", 10)
    assert len(hits) == 2


def test_cli_search_prints_ranked_lines(
    store: Store,
    settings: Settings,
    searcher: FtsSearcher,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INKSEEK_DATA_DIR", str(settings.data_dir))
    # The CLI searches the configured engine; point it at the fake's transcripts.
    monkeypatch.setattr(
        cli, "_searcher", lambda: (Store(settings.db_path), FtsSearcher(store, "fake", "1"))
    )

    assert cli.main(["search", "incline"]) == 0
    out = capsys.readouterr().out
    assert "notes.pdf  p.2" in out
    assert "incline" in out

    assert cli.main(["reindex", "--data-dir", str(settings.data_dir)]) == 0
    assert cli.main(["search", "nothing-here-at-all"]) == 0
    assert capsys.readouterr().err.strip().endswith("no matches")


@pytest.mark.parametrize("command", [["search", "anything"], ["reindex"]])
def test_cli_search_and_reindex_create_a_missing_data_directory(
    command: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "new" / "data"
    monkeypatch.delenv(ENGINE_ENV, raising=False)

    assert cli.main([*command, "--data-dir", str(data_dir)]) == 0
    assert (data_dir / "inkseek.db").is_file()


def test_cli_search_checks_the_engine_before_creating_the_data_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    data_dir = tmp_path / "data"
    monkeypatch.setenv(ENGINE_ENV, "tesseract")

    assert cli.main(["search", "anything", "--data-dir", str(data_dir)]) == 2
    assert "unknown engine 'tesseract'" in capsys.readouterr().err
    assert not data_dir.exists()


def test_cli_search_writes_any_unicode_to_a_piped_stdout(
    store: Store, settings: Settings, searcher: FtsSearcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "_searcher", lambda: (Store(settings.db_path), FtsSearcher(store, "fake", "1"))
    )
    buffer = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(buffer, encoding="cp1252"))

    assert cli.main(["search", "square matrix"]) == 0

    sys.stdout.flush()
    assert "λv" in buffer.getvalue().decode("utf-8")
