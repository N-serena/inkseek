"""Score recognition engines against transcripts typed by hand. See docs/DESIGN.md section 12.

An evaluation set is a directory of exported pages, each beside the transcript a person
typed for it:

    algebra-03.png   algebra-03.txt     an image, or a PDF with one page
    week-5.pdf       week-5.p2.txt      page 2 of a longer PDF

Both texts are normalized before they are compared, so the rates count misread words and
leave formatting aside:

- anything in square brackets is dropped: bracketed parts describe diagrams or mark
  unreadable words;
- a bullet mark (- * • · ‣ – —) at the start of a line is dropped;
- curly quotes become straight ones, and punctuation at either end of a word is stripped:
  `exclusion",` and `exclusion` are the same word. Symbols inside a word or standing on
  their own, as in `f(x) = -5`, stay;
- case is folded and whitespace collapsed.

Character error rate (CER) and word error rate (WER) are edit distances
divided by the length of the typed transcript. Totals add up edits and lengths over all
scored pages, so a long page weighs more than a short one.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from inkseek import documents, render
from inkseek.cache import Cache
from inkseek.recognition import Engine

log = logging.getLogger(__name__)

SOURCE_SUFFIXES = (".pdf", ".png", ".jpg", ".jpeg")
_REFERENCE_NAME = re.compile(r"^(?P<stem>.+?)(?:\.p(?P<page>[1-9][0-9]*))?\.txt$")
_BRACKETED = re.compile(r"\[[^\]]*\]")
_BULLET = re.compile(r"^[ \t]*[-*•·‣–—](?=\s|$)", re.MULTILINE)
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_EDGE_PUNCTUATION = ".,;:!?\"'«»…"


class EvalSetError(ValueError):
    """The evaluation set directory does not follow the layout above."""


@dataclass(frozen=True)
class Sample:
    name: str  # the transcript's file name without .txt
    source: Path
    media_type: str
    page_number: int
    reference: str


@dataclass(frozen=True)
class Score:
    char_edits: int
    chars: int
    word_edits: int
    words: int

    @property
    def cer(self) -> float:
        return self.char_edits / max(self.chars, 1)

    @property
    def wer(self) -> float:
        return self.word_edits / max(self.words, 1)

    def __add__(self, other: "Score") -> "Score":
        return Score(
            char_edits=self.char_edits + other.char_edits,
            chars=self.chars + other.chars,
            word_edits=self.word_edits + other.word_edits,
            words=self.words + other.words,
        )


@dataclass(frozen=True)
class PageResult:
    sample: Sample
    score: Score | None  # None when the engine failed on the page
    error: str | None = None
    cached: bool = False


def normalize(text: str) -> str:
    text = _BULLET.sub("", _BRACKETED.sub(" ", text)).translate(_QUOTES).casefold()
    words = (word.strip(_EDGE_PUNCTUATION) for word in text.split())
    return " ".join(word for word in words if word)


def edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    """Levenshtein distance: insertions, deletions and substitutions each cost one."""
    previous = list(range(len(hypothesis) + 1))
    for i, ref_item in enumerate(reference, start=1):
        current = [i]
        for j, hyp_item in enumerate(hypothesis, start=1):
            current.append(
                min(
                    previous[j] + 1,  # deletion
                    current[j - 1] + 1,  # insertion
                    previous[j - 1] + (ref_item != hyp_item),  # substitution or match
                )
            )
        previous = current
    return previous[-1]


def score(reference: str, hypothesis: str) -> Score:
    ref, hyp = normalize(reference), normalize(hypothesis)
    ref_words, hyp_words = ref.split(), hyp.split()
    return Score(
        char_edits=edit_distance(ref, hyp),
        chars=len(ref),
        word_edits=edit_distance(ref_words, hyp_words),
        words=len(ref_words),
    )


def load_set(directory: Path) -> list[Sample]:
    """Pair every .txt in the directory with the page it transcribes."""
    if not directory.is_dir():
        raise EvalSetError(f"{directory} is not a directory")
    samples: list[Sample] = []
    for reference in sorted(directory.glob("*.txt")):
        match = _REFERENCE_NAME.match(reference.name)
        if match is None:
            continue
        stem = match["stem"]
        candidates = [directory / f"{stem}{suffix}" for suffix in SOURCE_SUFFIXES]
        sources = [path for path in candidates if path.is_file()]
        if not sources:
            raise EvalSetError(f"{reference.name}: no {stem}.pdf, .png or .jpg next to it")
        if len(sources) > 1:
            raise EvalSetError(f"{reference.name}: more than one page file is named {stem}")
        source = sources[0]
        try:
            media_type = documents.sniff_media_type(source.read_bytes())
        except documents.UnsupportedMediaType as exc:
            raise EvalSetError(f"{source.name}: {exc}") from exc
        count = render.page_count(source, media_type)
        if match["page"] is None:
            if count > 1:
                raise EvalSetError(
                    f"{reference.name}: {source.name} has {count} pages; "
                    f"name the transcript {stem}.p<N>.txt"
                )
            page_number = 1
        else:
            page_number = int(match["page"])
            if page_number > count:
                raise EvalSetError(f"{reference.name}: {source.name} has {count} page(s)")
        samples.append(
            Sample(
                name=reference.name.removesuffix(".txt"),
                source=source,
                media_type=media_type,
                page_number=page_number,
                # utf-8-sig drops the byte-order mark Notepad may write
                reference=reference.read_text(encoding="utf-8-sig"),
            )
        )
    return samples


def render_samples(samples: Sequence[Sample], dpi: int) -> list[tuple[Sample, render.RenderedPage]]:
    """Render each source once, at the app's resolution, so cache entries are shared."""
    wanted = {(sample.source, sample.page_number) for sample in samples}
    rendered: dict[tuple[Path, int], render.RenderedPage] = {}
    for source, media_type in sorted({(sample.source, sample.media_type) for sample in samples}):
        for page in render.render(source, media_type, dpi=dpi):
            if (source, page.page_number) in wanted:
                rendered[(source, page.page_number)] = page
    return [(sample, rendered[(sample.source, sample.page_number)]) for sample in samples]


def evaluate(
    engine: Engine, pages: Sequence[tuple[Sample, render.RenderedPage]], cache: Cache
) -> list[PageResult]:
    """Score the engine on every page, reading and filling the recognition cache."""
    results: list[PageResult] = []
    for sample, page in pages:
        transcript = cache.get(engine, page.content_hash)
        cached = transcript is not None
        if transcript is None:
            try:
                transcript = engine.recognize(page.png)
            except Exception as exc:  # one failed page leaves the rest of the run intact
                log.warning("%s failed on %s: %s", engine.version, sample.name, exc)
                results.append(PageResult(sample, None, error=_first_line(exc)))
                continue
            cache.put(engine, page.content_hash, transcript)
        results.append(PageResult(sample, score(sample.reference, transcript.text), cached=cached))
    return results


def total(results: Sequence[PageResult]) -> Score | None:
    combined: Score | None = None
    for result in results:
        if result.score is not None:
            combined = result.score if combined is None else combined + result.score
    return combined


def format_pages(label: str, results: Sequence[PageResult]) -> str:
    width = max([len("page"), *(len(result.sample.name) for result in results)])
    header = f"{'page':<{width}}  {'chars':>6}  {'CER':>6}  {'words':>6}  {'WER':>6}  from"
    lines = [label, header]
    for result in results:
        if result.score is None:
            lines.append(f"{result.sample.name:<{width}}  failed: {result.error}")
        else:
            origin = "cache" if result.cached else "engine"
            lines.append(f"{_row(result.sample.name, width, result.score)}  {origin}")
    combined = total(results)
    if combined is not None:
        lines.append(_row("all", width, combined))
    return "\n".join(lines)


def format_summary(reports: Sequence[tuple[str, Sequence[PageResult]]]) -> str:
    width = max([len("engine"), *(len(label) for label, _ in reports)])
    lines = [f"{'engine':<{width}}  {'pages':>7}  {'CER':>6}  {'WER':>6}"]
    for label, results in reports:
        combined = total(results)
        scored = sum(result.score is not None for result in results)
        pages = f"{scored}/{len(results)}"
        if combined is None:
            lines.append(f"{label:<{width}}  {pages:>7}  {'-':>6}  {'-':>6}")
        else:
            rates = f"{combined.cer:>6.1%}  {combined.wer:>6.1%}"
            lines.append(f"{label:<{width}}  {pages:>7}  {rates}")
    return "\n".join(lines)


def _row(name: str, width: int, score: Score) -> str:
    return (
        f"{name:<{width}}  {score.chars:>6}  {score.cer:>6.1%}  {score.words:>6}  {score.wer:>6.1%}"
    )


def _first_line(exc: Exception) -> str:
    lines = str(exc).strip().splitlines()
    return (lines[0] if lines else type(exc).__name__)[:120]
