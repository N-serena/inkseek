# Plan

Task decomposition and status. Design and rationale live in `DESIGN.md`;
decisions in `DECISIONS.md`. One step per session turn; each step is one commit.

Status: `todo` | `doing` | `done` | `blocked`

## MVP

| # | Step | Depends on | Status |
|---|---|---|---|
| 1 | Scaffold: Python project, Vite frontend, quality tools, samples folder | - | done |
| 2 | API contract: response models, stub routes, generated frontend types | 1 | todo |
| 3 | `store` and `documents`: schema, upload endpoint, original download | 2 | todo |
| 4 | `render` and `processing` without recognition; page rows and PNGs; status | 3 | todo |
| 5 | Claude `Engine`, `cache`, transcripts filled, per-page failure recording | 4 | todo |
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

- Page rendering resolution (measured in step 5).
- Render and cache retention (decided in step 4).
