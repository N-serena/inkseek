# Decisions

Newest first. Each entry: what was decided, why, and what it rules out.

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
