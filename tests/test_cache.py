from pathlib import Path

import pytest

from inkseek.cache import Cache
from inkseek.recognition import Span, Transcript
from tests.conftest import FakeEngine

HASH = "ab" * 32


def transcript(engine: FakeEngine, text: str = "hello\nworld") -> Transcript:
    return Transcript(
        text=text,
        engine=engine.id,
        engine_version=engine.version,
        spans=(Span("hello", 0.1, 0.1, 0.5, 0.2),),
    )


def test_put_then_get_round_trips(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    engine = FakeEngine()
    cache.put(engine, HASH, transcript(engine))

    assert cache.get(engine, HASH) == transcript(engine)
    assert (tmp_path / "fake" / "1" / f"{HASH}.json").is_file()


def test_miss_for_unknown_page_or_other_engine_version(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    engine = FakeEngine()
    cache.put(engine, HASH, transcript(engine))

    assert cache.get(engine, "cd" * 32) is None
    other = FakeEngine()
    other.version = "2"
    assert cache.get(other, HASH) is None


def test_unreadable_entry_is_a_miss(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    engine = FakeEngine()
    cache.put(engine, HASH, transcript(engine))
    (tmp_path / "fake" / "1" / f"{HASH}.json").write_text("{not json", encoding="utf-8")

    assert cache.get(engine, HASH) is None


def test_rejects_unsafe_path_segments(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    engine = FakeEngine()
    engine.version = "../x"
    with pytest.raises(ValueError):
        cache.get(engine, HASH)
