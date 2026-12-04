# Decisions

Newest first. Each entry: what was decided, why, and what it rules out.

## 2026-12-01 — Positions are optional in the schema from the start

The `spans` table exists in the MVP schema and the API returns an empty list
until an engine fills it. Avoids a migration and a frontend rewrite when
highlighting lands.

## 2026-12-01 — SQLite with FTS5 trigram for search

One file, no server, misspelling tolerance built in. Verified FTS5 is
available in the SQLite bundled with the installed Python (3.50). A vector
or semantic index is a later experiment, not a replacement.

## 2026-12-01 — Claude API is the first recognition engine

Fastest route to a working pipeline. Local open-source models are the
comparison experiment (step 9), measured against the evaluation set from
step 8. Default model `claude-opus-5-5`; results cached on disk keyed by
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
