from collections.abc import Callable
from pathlib import Path

import pytest

from inkseek import cli, evaluate, recognition
from inkseek.cache import Cache
from inkseek.config import Settings
from inkseek.evaluate import EvalSetError
from inkseek.recognition import RecognitionError, Transcript
from tests.conftest import make_pdf, make_png


class ScriptedEngine:
    """Returns the queued outputs in order; a queued exception is raised instead."""

    id = "scripted"
    version = "1"

    def __init__(self, *outputs: str | Exception) -> None:
        self.outputs = list(outputs)
        self.calls = 0

    def recognize(self, png: bytes) -> Transcript:
        self.calls += 1
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return Transcript(text=output, engine=self.id, engine_version=self.version)


def factory(*outputs: str | Exception) -> Callable[[str, str], ScriptedEngine]:
    """Stands in for recognition.engine_from_spec."""

    def build(spec: str, default_model: str) -> ScriptedEngine:
        return ScriptedEngine(*outputs)

    return build


def write_set(directory: Path, files: dict[str, bytes | str]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = directory / name
        if isinstance(content, str):
            path.write_text(content, encoding="utf-8")
        else:
            path.write_bytes(content)
    return directory


def test_normalize_folds_case_whitespace_and_brackets() -> None:
    text = "  The  Roots\nof [diagram: axes] det(A) [?] "
    assert evaluate.normalize(text) == "the roots of det(a)"


def test_normalize_drops_bullets_and_punctuation_at_word_edges() -> None:
    text = (
        "* Drafting NFRs\n"
        "- locks, mutual “exclusion”,\n"
        "  • the student’s notes...\n"
        "f(x) = -5 * y\n"
        "—\n"
    )
    assert evaluate.normalize(text) == (
        "drafting nfrs locks mutual exclusion the student's notes f(x) = -5 * y"
    )


def test_edit_distance() -> None:
    assert evaluate.edit_distance("kitten", "sitting") == 3
    assert evaluate.edit_distance("", "abc") == 3
    assert evaluate.edit_distance("abc", "") == 3
    assert evaluate.edit_distance(["a", "b"], ["a", "b"]) == 0
    assert evaluate.edit_distance(["the", "cat"], ["the", "hat", "sat"]) == 2


def test_score_counts_character_and_word_errors() -> None:
    assert evaluate.score("the roots of det A", "The roots\nof det A [graph]").char_edits == 0

    one_word_off = evaluate.score("the roots of det A", "the roofs of det A")
    assert (one_word_off.char_edits, one_word_off.chars) == (1, 18)
    assert (one_word_off.word_edits, one_word_off.words) == (1, 5)
    assert one_word_off.wer == pytest.approx(0.2)
    assert one_word_off.cer == pytest.approx(1 / 18)


def test_load_set_pairs_pages_with_transcripts(tmp_path: Path) -> None:
    directory = write_set(
        tmp_path / "set",
        {
            "a.png": make_png(),
            "week.pdf": make_pdf(["one", "two"]),
            "week.p2.txt": "two",
            "README.md": "not a transcript",
        },
    )
    (directory / "a.txt").write_text("alpha", encoding="utf-8-sig")

    samples = evaluate.load_set(directory)

    assert [(s.name, s.source.name, s.page_number) for s in samples] == [
        ("a", "a.png", 1),
        ("week.p2", "week.pdf", 2),
    ]
    assert samples[0].reference == "alpha"
    assert samples[0].media_type == "image/png"


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"orphan.txt": "x"}, "no orphan.pdf"),
        ({"week.pdf": make_pdf(["one", "two"]), "week.txt": "x"}, "name the transcript"),
        ({"week.pdf": make_pdf(["one", "two"]), "week.p3.txt": "x"}, "has 2 page"),
        ({"a.png": make_png(), "a.pdf": make_pdf(["one"]), "a.txt": "x"}, "more than one"),
        ({"a.png": b"not an image", "a.txt": "x"}, "expected a PDF"),
    ],
)
def test_load_set_rejects_what_it_cannot_pair(
    tmp_path: Path, files: dict[str, bytes | str], message: str
) -> None:
    with pytest.raises(EvalSetError, match=message):
        evaluate.load_set(write_set(tmp_path / "set", files))


def test_load_set_needs_a_directory(tmp_path: Path) -> None:
    with pytest.raises(EvalSetError, match="not a directory"):
        evaluate.load_set(tmp_path / "missing")


def test_evaluate_scores_pages_records_failures_and_uses_the_cache(
    tmp_path: Path, settings: Settings
) -> None:
    directory = write_set(
        tmp_path / "set",
        {
            "a.png": make_png(color="white"),
            "a.txt": "alpha beta",
            "b.png": make_png(color="black"),
            "b.txt": "gamma",
        },
    )
    pages = evaluate.render_samples(evaluate.load_set(directory), settings.render_dpi)
    cache = Cache(settings.cache_dir)

    first = evaluate.evaluate(
        ScriptedEngine("alpha beta", RecognitionError("unreadable")), pages, cache
    )
    assert first[0].score is not None and first[0].score.wer == 0
    assert not first[0].cached
    assert first[1].score is None
    assert first[1].error == "unreadable"

    engine = ScriptedEngine("gamma ray")
    second = evaluate.evaluate(engine, pages, cache)
    assert engine.calls == 1
    assert second[0].cached
    assert second[1].score is not None and second[1].score.word_edits == 1

    combined = evaluate.total(second)
    assert combined is not None
    assert (combined.word_edits, combined.words) == (1, 3)


def test_cli_eval_prints_a_table_per_engine_and_a_summary(
    tmp_path: Path,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("INKSEEK_DATA_DIR", str(settings.data_dir))
    directory = write_set(tmp_path / "set", {"a.png": make_png(), "a.txt": "alpha beta"})
    monkeypatch.setattr(recognition, "engine_from_spec", factory("alpha bets"))

    assert cli.main(["eval", str(directory), "--data-dir", str(settings.data_dir)]) == 0

    out = capsys.readouterr().out
    assert "scripted/1" in out
    assert "10.0%" in out  # one character of ten
    assert "50.0%" in out  # one word of two
    assert "1/1" in out


def test_cli_eval_reports_failed_pages_and_bad_input(
    tmp_path: Path,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("INKSEEK_DATA_DIR", str(settings.data_dir))
    directory = write_set(tmp_path / "set", {"a.png": make_png(), "a.txt": "alpha"})
    monkeypatch.setattr(
        recognition,
        "engine_from_spec",
        factory(RecognitionError("no key")),
    )

    assert cli.main(["eval", str(directory)]) == 1
    assert "failed: no key" in capsys.readouterr().out

    empty = write_set(tmp_path / "empty", {})
    assert cli.main(["eval", str(empty)]) == 2
    assert "no transcripts" in capsys.readouterr().err


def test_engine_from_spec() -> None:
    assert recognition.engine_from_spec("claude").version == "claude-opus-5-5-p1"
    assert recognition.engine_from_spec("claude", "m").version == "m-p1"
    assert recognition.engine_from_spec("claude:claude-sonnet-5-5").version == (
        "claude-sonnet-5-5-p1"
    )
    with pytest.raises(ValueError, match="unknown engine"):
        recognition.engine_from_spec("tesseract")
