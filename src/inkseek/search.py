"""Search over transcripts. See docs/DESIGN.md section 9.

`FtsSearcher` queries the FTS5 trigram index that triggers in the schema keep in step
with the `transcripts` table. A query is a set of words and "quoted phrases"; every
term must occur. If nothing matches, the query is retried with each word loosened to
any of its trigrams, so a keyword with one or two wrong characters still finds its
page. Phrases stay exact.
"""

import re
from dataclasses import dataclass
from typing import Protocol

from inkseek.store import Store

TRIGRAM = 3  # the index holds nothing shorter
SNIPPET_CONTEXT = 60  # characters kept on each side of the first match
_MARK_START = "\x01"
_MARK_END = "\x02"


@dataclass(frozen=True)
class Hit:
    page_id: int
    score: float  # higher is better
    snippet: str


@dataclass(frozen=True)
class Term:
    text: str
    phrase: bool  # quoted in the query: matched exactly, never loosened


class Searcher(Protocol):
    def search(self, query: str, limit: int) -> list[Hit]: ...


class FtsSearcher:
    """Searches the transcripts of one engine version, the one processing writes."""

    def __init__(self, store: Store, engine: str, engine_version: str) -> None:
        self._store = store
        self._engine = engine
        self._engine_version = engine_version

    def search(self, query: str, limit: int) -> list[Hit]:
        terms = parse_terms(query)
        if not terms:
            return []
        hits = self._match(strict_expression(terms), limit)
        if not hits and any(not term.phrase for term in terms):
            hits = self._match(fuzzy_expression(terms), limit)
        return hits

    def rebuild(self) -> None:
        """Rebuild the index from the transcripts table."""
        with self._store.connect() as conn:
            conn.execute("insert into transcripts_fts(transcripts_fts) values ('rebuild')")

    def _match(self, expression: str, limit: int) -> list[Hit]:
        with self._store.connect() as conn:
            rows = conn.execute(
                """select t.page_id, -bm25(transcripts_fts) as score,
                          highlight(transcripts_fts, 0, ?, ?) as marked
                   from transcripts_fts
                   join transcripts t on t.id = transcripts_fts.rowid
                   where transcripts_fts match ?
                     and t.engine = ? and t.engine_version = ?
                   order by score desc, t.page_id
                   limit ?""",
                (_MARK_START, _MARK_END, expression, self._engine, self._engine_version, limit),
            )
            return [
                Hit(page_id=row["page_id"], score=row["score"], snippet=snippet(row["marked"]))
                for row in rows
            ]


def parse_terms(query: str) -> list[Term]:
    """Words and "quoted phrases", dropping anything too short to be in the index."""
    terms: list[Term] = []
    for phrase, word in re.findall(r'"([^"]*)"|(\S+)', query):
        text = (phrase or word).strip()
        if len(text) >= TRIGRAM:
            terms.append(Term(text, phrase=bool(phrase)))
    return terms


def strict_expression(terms: list[Term]) -> str:
    return " AND ".join(_quote(term.text) for term in terms)


def fuzzy_expression(terms: list[Term]) -> str:
    groups: list[str] = []
    for term in terms:
        if term.phrase:
            groups.append(_quote(term.text))
            continue
        trigrams = {term.text[i : i + TRIGRAM] for i in range(len(term.text) - TRIGRAM + 1)}
        groups.append("(" + " OR ".join(_quote(t) for t in sorted(trigrams)) + ")")
    return " AND ".join(groups)


def snippet(marked: str) -> str:
    """A window of the transcript around the first match, on one line, markers removed."""
    text = " ".join(marked.split())
    start = text.find(_MARK_START)
    end = text.find(_MARK_END, start)
    if start < 0 or end < 0:
        return _strip(text[: 2 * SNIPPET_CONTEXT])
    left = max(0, start - SNIPPET_CONTEXT)
    right = min(len(text), end + SNIPPET_CONTEXT)
    window = _strip(text[left:right])
    if left > 0:
        window = "..." + window
    if right < len(text):
        window = window + "..."
    return window


def _strip(text: str) -> str:
    return text.replace(_MARK_START, "").replace(_MARK_END, "")


def _quote(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'
