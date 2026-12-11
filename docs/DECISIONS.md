# Decisions

Newest first. Each entry: what was decided, why, and what it rules out.

## 2026-12-11 — Folder import uploads and processes in the command, one file at a time

`inkseek import <folder>` walks the folder and its subfolders in path order
and reads only `.pdf`, `.png`, `.jpg` and `.jpeg` files (any letter case).
Each file goes through `accept_upload`, so the bytes are still sniffed, the
original is stored once and read-only, and the document name is the file
name. Then the command processes it at once with `process_document` and the
configured engine, as `reprocess` does. Files already stored are reported as
`exists` with their status and left alone, as a repeated upload is: running
the import again picks up only new files, and failed documents are retried
with `inkseek reprocess`. A matching extension whose bytes are not a page is
`rejected`. Rejections and failed documents give exit code 1, while a missing
or empty folder gives 2.

Queuing the documents for the server instead was rejected: the server reads
its queue only at start, so a running server would not see them, and the
command would end before anything was transcribed. One known overlap: if
the server starts while an import is processing a document, it requeues that
document as interrupted, and both may transcribe it. Cached pages make the
second pass free once the first has finished them.

## 2026-12-10 — One engine setting for app and CLI; switching engines needs an explicit reprocess

`INKSEEK_ENGINE` holds an engine spec in the format `inkseek eval` already
takes (`claude`, `claude:<model>`, `openrouter:<model>`); the default `claude`
keeps the old behavior. The server, `search`, `reindex`, `recognize` and the
default for `eval` all build their engine from it, so search reads the same
engine's transcripts everywhere. An unknown spec stops a command at once with
exit code 2 (`EngineSpecError`); `serve` checks it before starting uvicorn.
`recognize --model` became `recognize --engine`.

Transcripts are stored per engine and version, and search reads only the
configured engine's, so a switch makes existing documents look empty until
they are transcribed again. `inkseek reprocess [ids]` does that through the
normal processing path: pages the engine has already transcribed are skipped,
cached results are free, and the other engine's transcripts stay, so
switching back costs nothing. Reprocessing at server start was rejected: a
temporary switch to a dearer model would then bill every page without being
asked. Documents that are queued or processing are skipped, since the
server's thread owns them.

## 2026-12-10 — The document view is a third hash route and needs no new API

`#/documents/{id}` shows a document's pages as a grid of thumbnails, each a
link to the page viewer, with the download link and the delete button. It
reads `GET /api/documents/{id}`, which already listed the pages, so the API
contract is unchanged. The document name in the list links to it, and the page
viewer links back with "All pages". Deleting from the view returns to the list.

While the document is queued or processing the view polls every two seconds,
the same interval as the list, through a shared `usePolling` hook, so pages
appear as they are rendered. Thumbnails are the full page renders, loaded
lazily, as `thumbnail_url` already pointed there; a thumbnail endpoint waits
until a long document feels slow.

## 2026-12-10 — Deleting a document removes its copy from inkseek and keeps the recognition cache

`DELETE /api/documents/{id}` removes the document's rows (pages, transcripts,
spans) in one transaction, so the FTS delete trigger takes the text out of the
search index with them. It then deletes the stored original and every render
no remaining page points at: identical pages in two documents share one render
by content hash, so a shared render stays. Originals were written read-only to
protect them from accidents; deletion is the user's explicit request, and the
file the user exported is never touched.

The recognition cache is kept. It is keyed by page content, so uploading the
same file again costs nothing, which is what "delete and upload again" needs.
A document that is queued or processing answers 409: the processing thread
would otherwise write pages for a document that no longer exists.

Ids are SQLite rowids without AUTOINCREMENT, so after the newest document is
deleted the next upload can receive its id, and an old link to a deleted page
can open a page of the new document. For one user this was judged harmless;
changing it means rebuilding existing tables.

## 2026-12-10 — The scorer ignores bullet marks and punctuation at word edges

A one-page trial (Claude against Qwen3.5 9B, 38 words) scored Claude at 5.3%
WER, but both of its "errors" were formatting: a `* ` bullet the reference left
out, and `exclusion",` against `exclusion`. Both engines made them, so they
said nothing about reading. Normalization now drops a bullet mark at the start
of a line and strips punctuation from the ends of words, and treats curly and
straight quotes alike. On that page Claude then scores 0% and Qwen 5.9%: two
of 34 words (the reference's own four dash bullets no longer count as words),
both of them the writer's own spellings replaced by standard ones
(`adaptativity` read as `adaptability`, `pel` as `per`).

Symbols inside a word or standing on their own (`f(x)`, `=`, `-5`, a `*` in
mid-line) still count, so a misread formula is still an error. A dash used as
a bullet is dropped only at the start of a line, where it cannot be a minus
sign. The rule changed before any baseline was recorded, so no recorded
number is affected.

## 2026-12-10 — Qwen3.5 9B replaces Qwen3-VL 8B; the chat engine retries and names the upstream error

The first real run of `qwen/qwen3-vl-8b-instruct` failed with 429 on every
request. Its only OpenRouter provider, Parasail, was rate-limited for all
callers (`limit_source: upstream_provider_shared_pool`), with or without the
privacy settings. `qwen/qwen3.5-9b` is the same size class, so a local copy
later fits the same 15 GB, takes images, costs less, and has ten providers;
with `zdr` and `data_collection: deny` it was routed to PrimeIntellect and read
a synthetic image correctly in under a second. It becomes the step 10
candidate. The Qwen3-VL model stays usable by its spec.

`ChatEngine` now retries 408, 429 and 5xx answers after 2, 8 and 30 seconds,
as the Anthropic SDK does for Claude, so a brief rate limit does not fail a
page in a twenty-page run. Other errors fail at once. An error message now
carries the provider's own reason from `error.metadata.raw`: OpenRouter's
`message` is a generic "Provider returned error".

## 2026-12-10 — The second engine is an open model through OpenRouter, in the chat completions format

Step 10 compares Claude with Qwen3-VL 8B (`qwen/qwen3-vl-8b-instruct`), reached
through OpenRouter for now. Installing a local model was set aside: the machine
has a Radeon 780M and 15 GB of RAM, so a local model runs on the CPU at minutes
per page, and Smart App Control has blocked pip-installed native binaries
before. OpenRouter lists the model at $0.25 / $0.75 per million tokens, around
0.1 cent a page against 1.4 for Claude. A local copy would save little more than
that; its reason is privacy and offline use, which stays the goal of I2.

`ChatEngine` speaks the OpenAI chat completions format with the standard
library's `urllib`, so it adds no dependency. A `ChatProvider` holds the base
URL, the key variable and fields added to every request. Ollama serves the same
format, so the offline engine is one more provider entry. Hugging Face's
inference router was rejected for this model: its page says the model is served
through OpenRouter.

Pages now may leave the machine for a second company. Every OpenRouter request
sets `provider.data_collection: "deny"` and `provider.zdr: true`, so it is only
routed to providers that keep no data. The chat engine has its own prompt
version; its system prompt is Claude's plus one sentence asking for plain lines,
which leaves the Claude cache valid. An engine version replaces characters a
path cannot hold, so `qwen/qwen3-vl-8b-instruct` is cached under
`openrouter/qwen_qwen3-vl-8b-instruct-p1/`.

## 2026-12-10 — Settings and the API key can come from a `.env` file

`inkseek` loads `.env` from the working directory when it starts, with
python-dotenv (already installed through `uvicorn[standard]`). Variables set in
the terminal win, so one run can still override a value. The key then lives in
one ignored file scoped to this project; `setx` was rejected because it hands the
key to every program run as the user. `.env.example` lists the variables.

Only the console entry point (`cli.run`) reads the file. Tests call `cli.main`
and the API's `create_app`, so a developer's `.env` never points them at real
data or a real key.

`python -m inkseek` runs the same entry point, and the README and launch
configuration use it. Smart App Control on this machine blocks the pip-generated
`inkseek.exe` launcher once pip rewrites it, while the signed `python.exe` runs.

## 2026-12-06 — Evaluation compares normalized text and shares the app's cache

An evaluation set is a folder of exported pages, each beside a `.txt` typed by
hand (`week-5.p2.txt` for page 2 of `week-5.pdf`). Pairing by file name needs no
manifest to keep in step. The folder is ignored by git like `samples/`, since the
pages are personal notes.

Both texts are case folded, whitespace collapsed, and bracketed parts dropped
before comparing. Search ignores case and line breaks, so errors there do not
matter, and bracketed descriptions of diagrams have no right wording to compare
against. Totals add edits and lengths over all pages, so a long page weighs
more than a short one, which matches how much text each page puts in the index.

`inkseek eval` renders at the app's resolution and reads and fills the app's
recognition cache. It therefore scores exactly the images the app sends, a page
the app already processed costs nothing, and rerunning an engine is free. An
engine is named as `claude` or `claude:<model>`, repeatable, so comparing models
(I8) needs no code.

## 2026-12-05 — The page viewer is a hash route; page detail carries status and error

The frontend picks its screen from the URL hash: `#/pages/{id}` shows a page,
anything else the search screen. A result is then a plain link, so it opens in
a new tab and the back button returns to the results. A router library was
rejected for two routes. The search screen stays mounted, hidden, while a page
is open, so its results and the status polling survive the visit.

`GET /api/pages/{id}` returns the transcript of the configured engine and
version, the same one search reads, so the viewer shows the text that matched.
The contract gained `status` and `error` on the page, which lets the viewer say
why a page has no transcript instead of showing an empty panel. The image route
serves the stored render and is a 404 when a page failed before its render was
written. The fixed example module from step 2 is gone; every route is real.

## 2026-12-05 — The UI polls the document list only while something is in progress

The page fetches the document list on load and after each upload from the
form, and every two seconds while any document is queued or processing.
Once everything is ready or failed it stops. Server-sent events or a
websocket were considered and rejected: one user watching a handful of
documents does not justify a second transport. A document uploaded by
other means (curl, the CLI later) appears on the next reload or upload.

The frontend is one page with a search panel above the document table, and
the thin API client in `src/api/client.ts` is the only place `fetch` is
called, typed from the generated schema.

## 2026-12-05 — Triggers keep the FTS index in step; the searcher only reads

`transcripts_fts` is an external-content FTS5 table, which must be told the
old text when a row changes. Triggers on `transcripts` do that for every code
path, so the `Searcher` protocol has no `index` method: it is `search` only,
plus `rebuild` on the FTS implementation for data written before the triggers
existed (`inkseek reindex`). A searcher that keeps its own index (semantic
search, I7) adds its own hook when it arrives.

## 2026-12-05 — Exact terms first, trigram-loosened words only when nothing matches

A query is words and "quoted phrases", all required, matched as substrings
(the trigram tokenizer gives that for free, so `eigen` finds `eigenvalues`).
Only when that returns nothing is each word loosened to any of its trigrams,
ranked by bm25, which is what makes a keyword with one or two wrong
characters find its page. Phrases are never loosened. Running the fuzzy
form always would bury exact hits under pages that share a common trigram.

Search is restricted to the transcripts of the configured engine and version,
the ones processing writes, so one page yields one hit. Snippets are built
in Python from FTS5's `highlight` output because its own `snippet` counts
trigrams as tokens and tops out at about sixty characters.

## 2026-12-04 — The Claude engine fits the page to 1568 px before sending it

The API scales any image above 1568 px on its longer side down to that size
before counting tokens, so sending more pixels costs upload time and nothing
else. The engine resizes to fit; the render resolution stays at 150 dpi for
the viewer. This closes the open question on rendering resolution for the
Claude engine: above roughly 130 dpi for A4 the engine sees the same image.
Accuracy at lower resolutions is a step 9 measurement.

Also fixed in the engine: effort `low` (transcription needs little reasoning;
step 9 can compare), structured output `{lines: [...]}` so the transcript
parses without guessing, and a server-side fallback on safety refusals so a
declined page is retried on another model inside the same request. The
engine version is `<model>-p<prompt revision>`, so a prompt change invalidates
only that engine's cache entries.

## 2026-12-04 — Engines take PNG bytes; cache is `cache/<engine>/<version>/<hash>.json`

`Engine.recognize` takes the rendered PNG bytes, which is what the Claude API
wants and what a local model decodes in one line. The cache keys on page
content hash, engine id and engine version as directories, so a version can
be deleted with one `rm`. A page is skipped on re-run only when it is ready,
its render hash is unchanged, and a transcript from the current engine
version exists; a new engine version therefore recognizes every page again
(through the cache if it has seen the page).

## 2026-12-04 — Renders are kept, keyed by page content hash

A rendered page lives at `renders/<hash>.png` and is never deleted by the
app. Pages are a few hundred kilobytes each, re-rendering is cheap but not
free, and the hash means identical pages across uploads share one file.
Regenerate-on-demand was considered and rejected as complexity without a
storage problem to solve.

## 2026-12-04 — One worker thread, one document at a time

Processing runs on a single background thread inside the API process,
draining a queue of document ids. Upload returns 202 at once. A document
left in `processing` by a stopped server is set back to `queued` on startup
and processed again; pages whose render hash is unchanged are skipped.
Parallel workers would only matter once recognition (step 5) is the
bottleneck, and the Claude engine's rate limits argue for serial anyway.

## 2026-12-04 — A document that yields no pages is a failure

PyMuPDF opens some malformed files without error and reports zero pages.
Such a document is marked `failed` with "document has no pages" so the UI
shows it, instead of a `ready` document with nothing to search.

## 2026-12-04 — Media type comes from the file's leading bytes

The upload route ignores the client's declared content type and sniffs the
first bytes for PDF, PNG or JPEG signatures. Anything else is a 415 and
nothing is written. The stored `media_type` is therefore always one the
renderer can handle.

## 2026-12-04 — One SQLite connection per store call

`Store` opens and closes a connection inside each method, in WAL mode. The
API handlers and the background processing thread (step 4) then share one
store object without sharing a connection. Opening a connection to a local
file costs well under a millisecond; a pool would be premature.

## 2026-12-04 — The OpenAPI schema is committed and checked, not fetched live

`inkseek openapi` writes `frontend/src/api/openapi.json`; `npm run gen-types`
turns it into `src/api/types.ts`. A Python test fails when the committed
schema differs from the app's, so a contract change is visible in the diff
and the frontend never generates from a server it has to start first.

## 2026-12-04 — Frontend pinned to TypeScript 5

The Vite template chose TypeScript 7; `openapi-typescript` requires 5.x.
TypeScript 5.9 covers every option the template's tsconfig uses.

## 2026-12-04 — Persistent on-disk store in one data directory

Database, originals, renders and recognition cache live under one
configurable directory. Volatile per-session memory was considered and
rejected: preserving originals is itself a persistence requirement,
recognition is paid for once, and an index that empties on restart is not
useful. Tests point the store at a temporary directory.

## 2026-12-04 — Originals are written once at upload and never modified

Uploaded bytes are stored under their content hash and served back
byte-identical. All processing works on rendered copies. This is how the
reliability requirement (failures must not corrupt originals) is met.

## 2026-12-04 — Upload through the UI is the primary input

Replaces the earlier design of scanning a synced folder from the command
line. Processing runs as a background task in the API process and each
document carries a status (queued, processing, ready, failed). A
command-line folder import remains as improvement I5 on the same code path.

## 2026-12-04 — Page images are sent to the Claude API; recorded as a privacy cost

The MVP engine sends every page image to Anthropic's API. Everything else
stays on the machine and the API binds to localhost. The local engine in
improvement I2 is the fully offline alternative.

## 2026-12-01 — Positions are optional in the schema from the start

The `spans` table exists in the MVP schema and the API returns an empty list
until an engine fills it. Avoids a migration and a frontend rewrite when
highlighting lands.

## 2026-12-01 — SQLite with FTS5 trigram for search

One file, no server, misspelling and phrase tolerance built in. Verified
FTS5 is available in the SQLite bundled with the installed Python (3.50).
Search sits behind a `Searcher` interface so a semantic or hybrid index can
be added later as an experiment.

## 2026-12-01 — Claude API is the first recognition engine

Fastest route to a working pipeline. Local open-source models are the
comparison experiment (step 10), measured against the evaluation set from
step 9. Default model `claude-opus-5-5`; results cached on disk keyed by
page content hash, engine id and engine version.

## 2026-12-01 — Python backend, React + TypeScript frontend

Recognition models, PDF rendering and evaluation tooling are Python-native.
The user wants a real frontend, so the UI is a Vite + React + TypeScript
project talking to a FastAPI JSON API. The API contract is written before
either side is implemented, and frontend types are generated from the
OpenAPI schema. All-TypeScript was considered and rejected because it makes
local model experiments awkward.

## 2026-12-01 — Input is PDF and image exports, not app data

The notes app exports PDF and images and does not expose stroke data. Taking
exports keeps the system independent of which app the notes are written in.
Stroke-based (online) recognition is ruled out for now.
