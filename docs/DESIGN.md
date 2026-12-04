# inkseek — design document

Search across handwritten notes exported from an iPad notes app.

| | |
|---|---|
| Status | Draft, awaiting review |
| Date | 2026-12-01 |
| Scope | Personal tool, single user, runs on one Windows laptop |

## 1. Problem

School notes are handwritten in a notes app on an iPad. The app can export
pages as PDF or images but cannot search handwriting. Finding "the lecture
where we covered eigenvalues" means paging through notebooks by hand.

Apple Notes, OneNote, Goodnotes and others solve this with built-in handwriting
recognition. This project rebuilds that capability as a standalone system, for
the purpose of learning how such a system is designed end to end: ingestion,
recognition, indexing, search ranking, a user interface, and evaluation.

## 2. Goals and non-goals

Goals

- Type a query, get back the pages of my notes that contain it, ranked.
- See the actual page image for each hit, and eventually the location of the
  hit on the page.
- Work with any notes app that exports PDF or images.
- Re-running ingestion is cheap: unchanged pages are never recognized twice.
- Recognition engines are swappable and comparable with measured accuracy.

Non-goals

- Running on the iPad itself. Search happens on the laptop.
- Editing notes. The system is read-only over the exports.
- Multi-user access, authentication, or hosting on the internet.
- Replacing the notes app's own organisation. Notebook and page order come
  from the export's folder and file names.

## 3. Usage scenario

1. On the iPad, export a notebook (or a few pages) as PDF into a folder that
   syncs to the laptop (iCloud Drive for Windows, OneDrive, or similar).
2. On the laptop, run `inkseek ingest`. New or changed pages are rendered,
   recognized, and indexed. Output reports how many pages were processed.
3. Open the web UI in a browser, type a query, click a result, see the page.

## 4. Features

### 4.1 MVP

| ID | Feature | Acceptance check |
|---|---|---|
| F1 | Ingest a folder of PDF and image exports into pages | `inkseek ingest` on a sample folder reports N pages; re-running reports 0 new |
| F2 | Recognize handwriting on each page into plain text | Transcript stored per page; spot-check 5 pages reads correctly |
| F3 | Full-text search over transcripts, tolerant of recognition errors | Query for a word misspelled by the engine still finds the page |
| F4 | Search screen in the browser with ranked results and snippets | Type query, see results with notebook, page number, snippet |
| F5 | Page viewer showing the rendered page image for a hit | Click result, see the page at readable resolution |
| F6 | Recognition results cached on disk, keyed by page content and engine | Second ingest makes zero API calls (verify with a counter) |

### 4.2 Improvements, in rough priority order

| ID | Feature | Why |
|---|---|---|
| I1 | Evaluation set and script (character and word error rate) | Needed before any engine comparison means anything |
| I2 | Second recognition engine (local open-source model) | Compare accuracy, cost, latency, privacy |
| I3 | Word or line positions on the page | Enables hit highlighting in the viewer |
| I4 | Hit highlighting in the page viewer | The feature that makes the viewer genuinely useful |
| I5 | Watch the sync folder and ingest automatically | Removes the manual step |
| I6 | Notebook browsing (list notebooks, page through them) | Secondary navigation when search is not the right tool |
| I7 | Query suggestions and recent searches | Polish |
| I8 | Model comparison across Claude tiers for cost tuning | Informed by I1 |
| I9 | Diagram and formula handling (detect, describe, index description) | Science notes contain plenty of both |

## 5. Architecture

```
  iPad notes app --export PDF/PNG--> synced folder
                                         |
                                         v
                 +---------------- ingest pipeline (Python) ----------------+
                 |                                                          |
                 |  scan --> render pages --> hash --> recognize --> index   |
                 |              (PyMuPDF)      |        (engine)      |      |
                 |                             v           |          v      |
                 |                      skip if seen   disk cache   SQLite   |
                 +------------------------------------------------+---------+
                                                                  |
                   page images on disk <----------+               |
                                                  |               v
                                           search API (FastAPI, Python)
                                                        | JSON
                                                        v
                                           web UI (React + TypeScript)
```

Components

- **Ingest pipeline.** A command-line program. Walks the export folder, turns
  each PDF page or image into a page record, renders it to PNG, computes a
  content hash, and passes unseen pages to the recognition engine. Writes
  transcripts and metadata to SQLite.
- **Recognition engine.** A small interface (`recognize(image) -> Transcript`)
  with one implementation per engine. The MVP engine calls the Claude API
  with the page image. Every result is cached on disk keyed by
  `(content hash, engine id, engine version)`.
- **Store.** One SQLite file. Holds notebooks, pages, transcripts, optional
  positions, and an FTS5 full-text index. SQLite ships with Python and needs
  no server.
- **Search API.** FastAPI process serving JSON: search, page detail, page
  image, notebook list. Thin layer over the store.
- **Web UI.** Vite project in React and TypeScript. Two screens in the MVP:
  search and page viewer.

The API is the contract between the Python side and the TypeScript side. It
is written down and agreed before either side is implemented (section 8).

## 6. Technology

| Concern | Choice | Reason |
|---|---|---|
| Pipeline and API language | Python 3.13 | Every recognition model and OCR toolkit worth trying is a Python package; evaluation tooling is Python-native |
| PDF rendering | PyMuPDF | One call renders a page to a bitmap at a chosen DPI; fast; handles the image-only PDFs that notes apps produce |
| Image handling | Pillow | Resize, crop, format conversion |
| Recognition, MVP | Claude API via the `anthropic` SDK, model `claude-opus-5-5` | Strong on handwriting, context-aware, returns structured output; no model to host |
| Recognition, later | Local models via Hugging Face transformers (TrOCR, Florence-2, Qwen-VL family), PaddleOCR or docTR | Free, private, give positions; the comparison is the interesting experiment |
| Storage | SQLite via the standard library, FTS5 with the trigram tokenizer | Zero setup; FTS5 confirmed available in the installed SQLite 3.50 |
| API | FastAPI + uvicorn | Typed request and response models via pydantic; automatic OpenAPI schema the frontend generates types from |
| Frontend | Vite + React + TypeScript | Most transferable choice; the Vite dev server proxies to the API |
| Python quality | pytest, pyright, ruff | Tests, static types as module contracts, formatting |
| Frontend quality | vitest, eslint, prettier | Same roles on the TypeScript side |
| Packaging | `pyproject.toml` with a virtual environment; `package.json` | One install command per side |

Runtimes present on the machine as of 2026-12-01: Python 3.13.15, Node 24.19.
None of the quality tools above are installed yet; the scaffold step installs
them inside the project.

## 7. Data model

```
notebooks
  id             integer primary key
  name           text          -- from folder or file name
  source_path    text unique   -- export file or folder

pages
  id             integer primary key
  notebook_id    integer references notebooks
  page_number    integer       -- 1-based within the notebook
  content_hash   text          -- sha256 of the rendered page bitmap
  image_path     text          -- rendered PNG on disk
  width, height  integer       -- rendered pixel size
  source_mtime   real          -- cheap change check before hashing
  unique (notebook_id, page_number)

transcripts
  id             integer primary key
  page_id        integer references pages
  engine         text          -- e.g. "claude", "trocr"
  engine_version text          -- model id or package version
  text           text          -- full page transcript, one line per \n
  created_at     text
  unique (page_id, engine, engine_version)

spans                          -- optional; filled by engines that give positions
  id             integer primary key
  transcript_id  integer references transcripts
  text           text
  x0, y0, x1, y1 real          -- fractions of page width and height, 0..1
  ordinal        integer       -- reading order

transcripts_fts  (virtual, fts5, tokenize = 'trigram')
  text, content = transcripts, content_rowid = id
```

Notes

- One page can have several transcripts, one per engine. Search uses the
  engine marked active in configuration. This is what makes engine comparison
  cheap later.
- Positions are stored as fractions of page size so the frontend can draw
  them over any rendering resolution.
- The trigram tokenizer gives substring and misspelling tolerance directly in
  FTS5 with no second index.

## 8. API contract (draft, settled in step 2)

```
GET /api/search?q=eigen&limit=20
  -> { results: [ { page_id, notebook, page_number, score,
                    snippet, thumbnail_url } ] }

GET /api/pages/{id}
  -> { id, notebook, page_number, image_url, width, height,
       transcript, spans: [ { text, x0, y0, x1, y1 } ] }

GET /api/pages/{id}/image          -> image/png
GET /api/notebooks                 -> { notebooks: [ { id, name, page_count } ] }
GET /api/notebooks/{id}/pages      -> { pages: [ { id, page_number, thumbnail_url } ] }
```

`spans` is an empty list until I3 lands; the frontend treats it as optional
from the start. FastAPI publishes the OpenAPI schema, and the frontend
generates its TypeScript types from it so the two sides cannot silently drift.

## 9. Recognition engine interface

```python
class Transcript:
    text: str                    # whole page
    spans: list[Span]            # may be empty
    engine: str
    engine_version: str

class Engine(Protocol):
    id: str
    version: str
    def recognize(self, image: Image) -> Transcript: ...
```

The Claude engine sends the page as an image with a short system prompt
describing the context (handwritten school notes, which subject if known)
and asks for a line-by-line transcript, with diagrams and formulas
described in brackets. Output is requested as structured JSON so the
transcript parses deterministically.

Cost estimate for the Claude engine, to be measured in step 4: a page
rendered at roughly 1500 px on the long side costs on the order of 1,500
input tokens plus a few hundred output tokens. At current `claude-opus-5-5`
pricing that is around two cents per page, so a few hundred pages of notes
cost a few dollars, once. The cache means re-ingesting is free.

## 10. Key decisions and trade-offs

| Decision | Alternative considered | Why this way |
|---|---|---|
| App-agnostic input via PDF and image exports | Read the notes app's own format or stroke data | Exports are universal; stroke data would be more accurate but ties the system to one app, and this one does not expose it |
| Python backend plus TypeScript frontend | All TypeScript | Recognition and evaluation live in Python's ecosystem; the API boundary is a useful contract to practise |
| Claude as the first engine | Start with a local model | Fastest path to a working system; local models are the comparison experiment |
| Content hash as page identity | File path and mtime | Survives re-exports, renames, and reordering; mtime is only a cheap pre-check |
| Cache keyed by engine version | Cache by page only | Changing the prompt or model must invalidate results, and only those results |
| SQLite with FTS5 trigram | Separate search engine, or a vector store | One file, no server, misspelling tolerance built in; semantic search can be added later as an experiment |
| Positions optional from day one | Add them when needed | Costs one table now, avoids a schema migration and frontend rewrite later |

## 11. Implementation steps

Each step is one commit, verifiable on its own, and the session stops after it.

| Step | Deliverable | How to verify |
|---|---|---|
| 1 | Scaffold: `pyproject.toml`, virtual environment, `frontend/` Vite project, quality tools configured, `samples/` folder with a few exported pages, `.gitignore` | `pytest` and `npm test` both run and pass on a placeholder test |
| 2 | API contract: pydantic response models and FastAPI routes returning fixed example data; frontend types generated from the OpenAPI schema | `curl /api/search?q=x` returns the example; `npm run gen-types` produces a file that compiles |
| 3 | Rendering and hashing: PDF and image to PNG pages, content hash, `pages` and `notebooks` tables, `inkseek ingest` that records pages without recognizing them | Ingest the samples, inspect the SQLite file, re-run and see zero new pages |
| 4 | Claude engine behind the `Engine` interface, disk cache, `inkseek ingest` fills `transcripts` | Transcripts in the database; second run makes zero API calls (log counter) |
| 5 | FTS5 index and `inkseek search` on the command line | Query a known word and a misspelling of it; both return the page |
| 6 | Search endpoint for real, search screen in the frontend | Type a query in the browser, see ranked results with snippets |
| 7 | Page endpoints and the page viewer screen | Click a result, see the page image |
| 8 | Evaluation: ground-truth transcripts for ~20 pages, script printing CER and WER per engine | Script runs and prints a table |
| 9 | Second engine (local model), compared with the evaluation script | Table has two rows |
| 10 | Positions from an engine that provides them, `spans` filled, highlighting in the viewer | Hits are outlined on the page image |

Steps 1 through 7 are the MVP. Steps 8 onward are improvements I1 to I4.
Later improvements get added to `docs/PLAN.md` when they are scheduled.

## 12. Evaluation

- Ground truth: about twenty pages chosen to cover neat and messy writing,
  prose and formulas, transcribed by hand once.
- Metrics: character error rate and word error rate per page and overall.
  Word error rate is the one that predicts search quality.
- Search quality, later: a small set of (query, expected page) pairs and the
  rank at which the expected page appears.
- Every engine change or prompt change is run against the set before it is
  adopted.

## 13. Risks and open questions

- **Recognition quality on formulas and diagrams.** Vision models describe
  them inconsistently. Mitigation: ask for bracketed descriptions, accept that
  formula search is weak in the MVP, revisit in I9.
- **Positions from a vision model.** Claude does not return reliable
  coordinates. Mitigation: positions come from a separate engine or a line
  detector in I3; the schema already allows it.
- **Export friction.** Exporting from the iPad is manual. Mitigation: I5
  automates the laptop side; the iPad side stays manual.
- **API cost surprises.** Mitigation: the cache, a per-run page cap in
  configuration, and token usage logged per call.
- **Open: sync folder.** Which service carries exports from the iPad to the
  laptop. Affects only the path in configuration.
- **Open: page rendering resolution.** Trade-off between recognition
  accuracy and token cost. Step 4 measures two settings.
