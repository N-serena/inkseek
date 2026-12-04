# Plan

Task decomposition and status. Design and rationale live in `DESIGN.md`;
decisions in `DECISIONS.md`. One step per session turn; each step is one commit.

Status: `todo` | `doing` | `done` | `blocked`

## MVP

| # | Step | Depends on | Status |
|---|---|---|---|
| 1 | Scaffold: Python project, Vite frontend, quality tools, samples folder | - | todo |
| 2 | API contract: response models, stub routes, generated frontend types | 1 | todo |
| 3 | Rendering and hashing; `notebooks` and `pages` tables; `inkseek ingest` without recognition | 1 | todo |
| 4 | Claude engine, disk cache, `transcripts` filled by ingest | 3 | todo |
| 5 | FTS5 index and `inkseek search` on the command line | 4 | todo |
| 6 | Search endpoint and search screen | 2, 5 | todo |
| 7 | Page endpoints and page viewer screen | 2, 3 | todo |

## Improvements

| # | Step | Depends on | Status |
|---|---|---|---|
| 8 | Evaluation set and CER/WER script | 4 | todo |
| 9 | Second engine (local model) compared with the script | 8 | todo |
| 10 | Positions (`spans`) and hit highlighting in the viewer | 7, 9 | todo |

Unscheduled: I5 folder watching, I6 notebook browsing, I7 suggestions,
I8 model tier comparison, I9 diagrams and formulas. See `DESIGN.md` §4.2.

## Open questions

- Which sync service carries exports from the iPad to the laptop.
- Page rendering resolution (measured in step 4).
