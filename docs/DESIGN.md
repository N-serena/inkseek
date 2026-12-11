# inkseek — design document

Search across handwritten notes exported from an iPad notes app.

| | |
|---|---|
| Status | Draft, revised after review |
| Date | 2026-12-04 |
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

- Upload exported notes, type a query, get back the documents and pages that
  contain it, ranked.
- See the original page for each hit, and eventually the location of the hit
  on the page.
- Work with any notes app that exports PDF or images.
- Originals are kept intact and retrievable; processing never touches them.
- Re-running processing is cheap: unchanged pages are never recognized twice.
- Recognition engines and search techniques are swappable and comparable
  with measured accuracy.

Non-goals

- Running on the iPad itself. Search happens on the laptop.
- Editing notes. The system is read-only over the uploads.
- Multi-user access, authentication, or hosting on the internet.
- Organising notes beyond document and page. Document names come from the
  uploaded file names.

## 3. Usage scenario

1. On the iPad, export a notebook (or a few pages) as PDF or images.
2. In the web UI on the laptop, upload the files. Each becomes a document
   whose status moves from queued to processing to ready as pages are
   rendered, recognized and indexed.
3. Type a query, see matching documents and page numbers, click a hit, see
   the original page. Download the original document if needed.

## 4. Requirements

### 4.1 Functional, MVP

| ID | Requirement | Acceptance check |
|---|---|---|
| F1 | Accept PDF and image uploads | Upload a PDF and a PNG through the UI; both appear as documents |
| F2 | Preserve and retrieve original documents | Download returns a byte-identical copy of the upload; original files are never opened for writing after upload |
| F3 | Extract handwritten textual content from each page | Transcript stored per page; spot-check 5 pages reads correctly |
| F4 | Associate extracted text with its source page | Every transcript row references exactly one page; page detail shows its transcript |
| F5 | Index the extracted content | Search returns within the performance target after indexing |
| F6 | Accept keyword and phrase queries | `eigen` and `"eigen values"` both return the expected page; the phrase query excludes pages with the words apart |
| F7 | Return matching documents and page numbers, ranked | Results list document name, page number, snippet, in score order |
| F8 | View the matching original page | Click a result, see the page rendered at readable resolution |
| F9 | Show processing status per document | UI shows queued / processing / ready / failed; failed shows the error |
| F10 | Cache recognition results by page content and engine | Re-uploading the same file makes zero API calls (verify with a counter) |
| F11 | Single user, no authentication | API binds to localhost only |

### 4.2 Non-functional

| Quality | Requirement | How the design meets it |
|---|---|---|
| Accuracy | Retrieve relevant pages despite imperfect recognition | Trigram full-text index tolerates one or two wrong characters per word; evaluation set measures engine error rate (§12) |
| Performance | Responsive search once documents are indexed | Recognition is off the search path entirely; FTS5 answers in well under a second for thousands of pages |
| Reliability | Processing failures must not corrupt originals | Originals are written once at upload and read-only after; processing works on rendered copies; each page is its own transaction; failures are recorded per page and re-runs pick up only failed and new pages |
| Privacy | No unnecessary exposure of uploaded documents | Data stays in one local directory; the API listens on localhost; the only outbound traffic is page images sent to the recognition API, which is a recorded decision with an offline engine as the alternative (§10) |
| Maintainability | Components independently testable and replaceable | Module map in §5 with explicit interfaces (§8, §9); each module has its own tests and depends on others only through those interfaces |
| Extensibility | Future recognition models and search techniques | `Engine` and `Searcher` interfaces (§9); one transcript per engine per page so engines coexist |

### 4.3 Improvements, in rough priority order

| ID | Feature | Why |
|---|---|---|
| I1 | Evaluation set and script (character and word error rate) | Needed before any engine comparison means anything |
| I2 | Second recognition engine (local open-source model) | Compare accuracy, cost, latency, privacy; makes a fully offline mode possible |
| I3 | Word or line positions on the page | Enables hit highlighting in the viewer |
| I4 | Hit highlighting in the page viewer | The feature that makes the viewer genuinely useful |
| I5 | Command-line bulk import from a folder | Same code path as upload; convenient for large backlogs |
| I6 | Document browsing (list documents, page through them) | Secondary navigation when search is not the right tool |
| I7 | Semantic or hybrid search behind the `Searcher` interface | Finds pages by meaning, not just spelling |
| I8 | Model comparison across Claude tiers for cost tuning | Informed by I1 |
| I9 | Diagram and formula handling (detect, describe, index description) | Science notes contain plenty of both |

## 5. Architecture

```
  browser (React + TypeScript)
     | upload PDF/PNG            | search, view, download
     v                           v
  +--------------------- API (FastAPI, Python) ----------------------+
  |  documents  |  search  |  pages  |  originals                      |
  +------+-------------------------------------------------------------+
         | enqueue                       ^ read
         v                               |
  +--- processing (background, Python) ---+     +--- store (SQLite) ---+
  |  render pages -> hash -> recognize -> index |     |  documents, pages, |
  |     (PyMuPDF)     |      (Engine)     |      |     |  transcripts,      |
  |                   v         |         v      |     |  spans, FTS index  |
  |             skip if seen  cache     Searcher |     +--------------------+
  +---------------------------------------------+
                        |
                        v
         data directory: originals/  renders/  cache/  inkseek.db
```

Modules, each with its own tests

| Module | Responsibility | Depends on |
|---|---|---|
| `store` | SQLite schema, queries, transactions | nothing |
| `documents` | Accept an upload, write the original once, create the document record | store |
| `render` | PDF or image to PNG pages, content hash | nothing |
| `recognition` | `Engine` protocol and its implementations; the Claude engine first | nothing |
| `cache` | Recognition results on disk keyed by content hash and engine | nothing |
| `processing` | Runs render, cache, engine and store for one document; records status and per-page failures | all of the above |
| `search` | `Searcher` implementations; FTS5 first | store |
| `api` | HTTP routes; translates between JSON and the modules | documents, processing, search, store |
| `frontend/` | Upload, search, document view and page viewer screens | api, via generated types |

The API is the contract between the Python side and the TypeScript side. It
is written down and agreed before either side is implemented (§8).

## 6. Technology

| Concern | Choice | Reason |
|---|---|---|
| Pipeline and API language | Python 3.13 | Every recognition model and OCR toolkit worth trying is a Python package; evaluation tooling is Python-native |
| PDF rendering | PyMuPDF | One call renders a page to a bitmap at a chosen DPI; fast; handles the image-only PDFs that notes apps produce |
| Image handling | Pillow | Resize, crop, format conversion |
| Recognition, MVP | Claude API via the `anthropic` SDK, model `claude-opus-5-5` | Strong on handwriting, context-aware, returns structured output; no model to host |
| Recognition, second engine | Open vision models (Qwen3-VL) through an OpenAI-compatible chat completions API: OpenRouter now, a local Ollama server later | Measures an open model against Claude with no install; the same engine runs offline once the endpoint is local. Native ML packages are avoided because Smart App Control on the development machine blocks unsigned binaries |
| Storage | SQLite via the standard library, FTS5 with the trigram tokenizer | Zero setup; FTS5 confirmed available in the installed SQLite 3.50 |
| Background processing | FastAPI background tasks in the MVP | One process, no broker; a queue is only needed if processing ever outgrows one machine |
| API | FastAPI + uvicorn | Typed request and response models via pydantic; automatic OpenAPI schema the frontend generates types from |
| Frontend | Vite + React + TypeScript | Most transferable choice; the Vite dev server proxies to the API |
| Python quality | pytest, pyright, ruff | Tests, static types as module contracts, formatting |
| Frontend quality | vitest, oxlint, prettier | Same roles on the TypeScript side; oxlint is what the Vite template ships |
| Packaging | `pyproject.toml` with a virtual environment; `package.json` | One install command per side |

Runtimes present on the machine as of 2026-12-01: Python 3.13.15, Node 24.19.
None of the quality tools above are installed yet; the scaffold step installs
them inside the project.

## 7. Data model and storage

All state lives in one configurable data directory:

```
<data>/
  inkseek.db          SQLite database
  originals/<hash>    uploaded files, written once, never modified
  renders/<hash>.png  rendered pages
  cache/<engine>/<hash>.json   recognition results
```

```
documents
  id             integer primary key
  name           text          -- uploaded file name
  content_hash   text unique   -- sha256 of the uploaded bytes
  media_type     text          -- application/pdf, image/png, ...
  original_path  text          -- under originals/
  status         text          -- queued | processing | ready | failed
  error          text          -- set when status = failed
  page_count     integer
  uploaded_at    text

pages
  id             integer primary key
  document_id    integer references documents
  page_number    integer       -- 1-based within the document
  content_hash   text          -- sha256 of the rendered page bitmap
  image_path     text          -- under renders/
  width, height  integer       -- rendered pixel size
  status         text          -- pending | ready | failed
  error          text
  unique (document_id, page_number)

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

- Uploading a file whose bytes were seen before returns the existing
  document; nothing is reprocessed.
- One page can have several transcripts, one per engine. Search uses the
  engine marked active in configuration.
- Positions are stored as fractions of page size so the frontend can draw
  them over any rendering resolution.
- The trigram tokenizer gives substring, phrase and misspelling tolerance in
  FTS5 with no second index.

## 8. API contract (draft, settled in step 2)

```
POST /api/documents                 multipart file upload
  -> { id, name, status, page_count }        202 Accepted; processing starts

GET  /api/documents                 -> { documents: [ { id, name, status, page_count, uploaded_at } ] }
GET  /api/documents/{id}            -> { id, name, status, error, page_count,
                                         pages: [ { id, page_number, status, thumbnail_url } ] }
GET  /api/documents/{id}/original   -> the uploaded bytes, original media type
DELETE /api/documents/{id}          -> 204; rows, index entries, original and unshared
                                       renders removed, cache kept; 409 while queued
                                       or processing

GET  /api/search?q=eigen&limit=20
  -> { results: [ { page_id, document_id, document_name, page_number,
                    score, snippet, thumbnail_url } ] }

GET  /api/pages/{id}
  -> { id, document_id, document_name, page_number, status, error, image_url,
       width, height, transcript, spans: [ { text, x0, y0, x1, y1 } ] }
GET  /api/pages/{id}/image          -> image/png; 404 if the render was never written
```

`spans` is an empty list until I3 lands; the frontend treats it as optional
from the start. `thumbnail_url` points at the full page image until a
thumbnail endpoint is needed. FastAPI publishes the OpenAPI schema; it is
committed at `frontend/src/api/openapi.json`, the frontend generates its
TypeScript types from it with `npm run gen-types`, and a Python test fails
if the committed schema no longer matches the app.

## 9. Internal interfaces

```python
class Transcript:
    text: str                    # whole page
    spans: list[Span]            # may be empty
    engine: str
    engine_version: str

class Engine(Protocol):
    id: str
    version: str
    def recognize(self, png: bytes) -> Transcript: ...

class Hit:
    page_id: int
    score: float
    snippet: str

class Searcher(Protocol):
    def search(self, query: str, limit: int) -> list[Hit]: ...
```

The Claude engine sends the page as an image with a short system prompt
describing the context (handwritten school notes, which subject if known)
and asks for a line-by-line transcript, with diagrams and formulas
described in brackets. Output is requested as structured JSON so the
transcript parses deterministically.

Cost of the Claude engine, measured on the first real call (2026-12-10): one
handwritten page rendered at 1240 x 1748 px took 2,649 input tokens and 145
output tokens, a transcript of 351 characters. At `claude-opus-5-5` pricing
($4 input, $20 output per million tokens) that is 1.1 cents of input and 0.3
cents of output, about 1.4 cents a page. Input is fixed by the image size;
output grows with how much is written, so a dense page at 1,000 output tokens
costs about 3 cents. A few hundred pages of notes cost a few dollars, once. The
cache means reprocessing is free.

## 10. Key decisions and trade-offs

| Decision | Alternative considered | Why this way |
|---|---|---|
| Upload through the UI is the primary input | Scan a synced folder from the command line | Matches the requirement; keeps all state under the app's control; folder import stays as I5 on the same code path |
| Originals stored once, read-only, and served back | Treat the export folder as the source | Satisfies preservation and reliability directly; nothing after upload can damage an original |
| Persistent on-disk store | Volatile per-session memory | Preserving originals is itself a persistence requirement; recognition is paid once; a tool with an empty index each launch is not useful. Tests point the store at a temporary directory |
| Pages go to the Claude API for recognition | Local model from the start | Fastest path to a working system. Privacy cost is explicit: page images leave the machine. I2 provides a fully offline engine |
| App-agnostic input via PDF and image exports | Read the notes app's own format or stroke data | Exports are universal; stroke data would be more accurate but ties the system to one app, and this one does not expose it |
| Python backend plus TypeScript frontend | All TypeScript | Recognition and evaluation live in Python's ecosystem; the API boundary is a useful contract to practise |
| Background tasks in the API process | Separate worker and queue | One user, one machine; a queue adds moving parts with no benefit yet |
| Content hash as page identity | File path and mtime | Survives re-exports and renames; makes the cache and deduplication trivial |
| Cache keyed by engine version | Cache by page only | Changing the prompt or model must invalidate results, and only those results |
| SQLite with FTS5 trigram | Separate search engine, or a vector store | One file, no server, misspelling and phrase tolerance built in; semantic search is I7 behind `Searcher` |
| Positions optional from day one | Add them when needed | Costs one table now, avoids a schema migration and frontend rewrite later |

## 11. Implementation steps

Each step is one commit, verifiable on its own, and the session stops after it.

| Step | Deliverable | How to verify |
|---|---|---|
| 1 | Scaffold: `pyproject.toml`, virtual environment, `frontend/` Vite project, quality tools configured, `samples/` folder with a few exported pages, `.gitignore` | `pytest` and `npm test` both run and pass on a placeholder test |
| 2 | API contract: pydantic models and FastAPI routes from §8 returning fixed example data; frontend types generated from the OpenAPI schema | `curl /api/search?q=x` returns the example; `npm run gen-types` produces a file that compiles |
| 3 | `store` and `documents`: schema, upload endpoint writing the original and a document row with status `queued`, original download endpoint | Upload a sample through curl; downloaded bytes match; document listed |
| 4 | `render` and `processing` without recognition: pages rendered, hashed, recorded; status moves to `ready` | Upload a PDF, see page rows and PNGs; re-upload returns the same document with no work done |
| 5 | Claude `Engine`, `cache`, processing fills `transcripts`; per-page failure recording | Transcripts in the database; re-upload makes zero API calls (log counter); a forced failure marks one page failed and the rest ready |
| 6 | FTS5 `Searcher` and `inkseek search` on the command line | Keyword, misspelled keyword and phrase queries return the expected page |
| 7 | Search endpoint for real; upload and search screens in the frontend with document status | Upload in the browser, watch status reach ready, search, see ranked results |
| 8 | Page endpoints and the page viewer screen, with original download | Click a result, see the page; download the original |
| 9 | Evaluation: ground-truth transcripts for ~20 pages, script printing CER and WER per engine | Script runs and prints a table |
| 10 | Second engine (open model via OpenRouter, local later), compared with the evaluation script | Table has two rows |
| 11 | Positions from an engine that provides them, `spans` filled, highlighting in the viewer | Hits are outlined on the page image |

Steps 1 through 8 are the MVP. Steps 9 onward are improvements I1 to I4.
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
- The set lives in `eval/` (contents ignored by git), one `.txt` per page beside
  the exported file; `inkseek eval` prints a table per engine and a summary.
- Results of each run are kept in `docs/EVALUATION.md`, newest first.

## 13. Risks and open questions

- **Recognition quality on formulas and diagrams.** Vision models describe
  them inconsistently. Mitigation: ask for bracketed descriptions, accept that
  formula search is weak in the MVP, revisit in I9.
- **Positions from a vision model.** Claude does not return reliable
  coordinates. Mitigation: positions come from a separate engine or a line
  detector in I3; the schema already allows it.
- **Background tasks die with the process.** A document left in
  `processing` when the server stops is reset to `queued` on startup and
  resumed; per-page status makes the resume cheap.
- **API cost surprises.** Mitigation: the cache, a per-document page cap in
  configuration, and token usage logged per call.
- **Page rendering resolution.** Decided at step 5: the Claude engine fits
  the image to 1568 px on the long side before sending, which is the size the
  API scales to anyway, so the render DPI only affects the viewer. Accuracy at
  lower resolutions is measured in step 9 (see `DECISIONS.md`).
- **Render retention.** Decided at step 4: renders are kept under their
  content hash. Since step 12, deleting a document removes the renders no
  other page uses (see `DECISIONS.md`).
