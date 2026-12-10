# Plan

Task decomposition and status. Design and rationale live in `DESIGN.md`;
decisions in `DECISIONS.md`. One step per session turn; each step is one commit.

Status: `todo` | `doing` | `done` | `blocked`

## MVP

| # | Step | Depends on | Status |
|---|---|---|---|
| 1 | Scaffold: Python project, Vite frontend, quality tools, samples folder | - | done |
| 2 | API contract: response models, stub routes, generated frontend types | 1 | done |
| 3 | `store` and `documents`: schema, upload endpoint, original download | 2 | done |
| 4 | `render` and `processing` without recognition; page rows and PNGs; status | 3 | done |
| 5 | Claude `Engine`, `cache`, transcripts filled, per-page failure recording | 4 | done |
| 6 | FTS5 `Searcher` and `inkseek search` on the command line | 5 | done |
| 7 | Search endpoint; upload and search screens with document status | 6 | done |
| 8 | Page endpoints and page viewer screen, original download in UI | 4 | done |

## Improvements

| # | Step | Depends on | Status |
|---|---|---|---|
| 9 | Evaluation set and CER/WER script | 5 | doing |
| 10 | Second engine (open model via OpenRouter, local later) compared with the script | 9 | doing |
| 11 | Positions (`spans`) and hit highlighting in the viewer | 8, 10 | todo |

Unscheduled: I5 folder import, I6 document browsing, I7 semantic search,
I8 model tier comparison, I9 diagrams and formulas. See `DESIGN.md` §4.3.

## Open questions

- Step 10: `ChatEngine` and the `openrouter` provider are done and tested against
  stubs and a local HTTP server, but have not yet called OpenRouter. Needs
  `OPENROUTER_API_KEY` in `.env` and the step 9 set, then
  `inkseek eval --engine claude --engine openrouter:qwen/qwen3-vl-8b-instruct`.
  The request requires zero data retention (`provider.zdr`); if no provider of the
  model qualifies, OpenRouter answers 404 and every page fails with a message saying
  so. Then decide between dropping `zdr` (keeping `data_collection: deny`) and
  another model. Step 10 is done when both rows are recorded in `DECISIONS.md`.
- Step 9: `inkseek eval` is done; the evaluation set is not. It needs about twenty
  pages of real notes in `eval/`, each with a transcript typed by hand (layout in
  `eval/README.md`), and one run with `ANTHROPIC_API_KEY` set (in `.env`). Step 9 is done once
  that run's summary row is recorded in `DECISIONS.md` as the baseline for step 10.
- Transcripts written before step 6 (before the FTS triggers existed) need one
  `inkseek reindex`. Documents processed before step 5 are `ready` without
  transcripts; re-upload them or delete the data directory. No migration is
  planned for development data.
