# Evaluation results

Runs of `inkseek eval`, newest first. How pages are scored is described at the top of
`src/inkseek/evaluate.py` and in `DESIGN.md` §12. The pages are personal notes and stay
out of the repo (`eval/` is ignored by git); each run names the set it used.

Cost per page is computed from the token counts each engine logged, at the prices of
the day: Claude Opus 5.5 at $4 / $20 per million input / output tokens; Qwen through
OpenRouter as OpenRouter reported it (`usage.cost`).

## 2026-12-10: one-page trial, Claude Opus 5.5 against Qwen3.5 9B

Not a baseline. The set was one page (`system_design`: system design notes, 34 words
and 274 characters after normalization), and its reference started from Claude's
transcript, corrected against the image, so it leans toward Claude. The baseline is
the run on the full set of about twenty pages typed from the pages themselves.

Scorer: words only, ignoring bullet marks and punctuation at word edges (commit
b66edd2).

| Engine | CER | WER | Word errors | Input tokens | Output tokens | Cost per page |
|---|---|---|---|---|---|---|
| `claude/claude-opus-5-5-p1` | 0.0% | 0.0% | 0 of 34 | 2,649 | 145 | $0.0135 |
| `openrouter/qwen_qwen3.5-9b-p1` | 1.1% | 5.9% | 2 of 34 | 1,872 | 74 | $0.00034 |

- Both of Qwen's errors replace the writer's own spelling with a standard word:
  `adaptativity` read as `adaptability`, `pel` as `per`. A search for the standard
  word finds the page; a search for the word as written may not.
- Qwen costs about 1/40 of Claude per page on this page.
- Under the first scorer, which counted punctuation and bullet marks, the same
  transcripts scored Claude 1.4% CER / 5.3% WER and Qwen 2.4% / 10.5%, over 38
  words. The extra errors, a `*` bullet and `exclusion",` against `exclusion`, were
  made by both engines and were formatting, not reading; that led to the scorer
  change (see `DECISIONS.md`).
- Qwen3-VL 8B (`qwen/qwen3-vl-8b-instruct`) could not be scored: its only OpenRouter
  provider answered 429 to every request (rate-limited upstream for all callers).
- Connectivity check, not handwriting: two lines of printed text in a
  handwriting-style font were read exactly by Qwen3.5 9B in 0.7 s, for $0.00004.
