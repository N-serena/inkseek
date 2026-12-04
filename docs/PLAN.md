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
| 6 | FTS5 `Searcher` and `inkseek search` on the command line | 5 | todo |
| 7 | Search endpoint; upload and search screens with document status | 6 | todo |
| 8 | Page endpoints and page viewer screen, original download in UI | 4 | todo |

## Improvements

| # | Step | Depends on | Status |
|---|---|---|---|
| 9 | Evaluation set and CER/WER script | 5 | todo |
| 10 | Second engine (local model) compared with the script | 9 | todo |
| 11 | Positions (`spans`) and hit highlighting in the viewer | 8, 10 | todo |

Unscheduled: I5 folder import, I6 document browsing, I7 semantic search,
I8 model tier comparison, I9 diagrams and formulas. See `DESIGN.md` §4.3.

## Open questions

- The Claude engine has not yet run against the real API: no key was available in
  the step 5 session. First real run: `inkseek recognize samples/<page>.pdf` with
  `ANTHROPIC_API_KEY` set; note the token counts it logs in `DESIGN.md` §9.
- Step 6 must rebuild `transcripts_fts` from `transcripts` on startup (or on first
  index call): step 5 writes transcripts without touching the FTS table.
- Documents processed before step 5 are `ready` without transcripts. Re-upload or
  delete the data directory; no migration is planned for development data.
