# inkseek

Search across handwritten notes exported as PDF or images.

## Layout

```
src/inkseek/   Python package: store, processing, recognition, search, API
tests/         Python tests
frontend/      Vite + React + TypeScript web UI
samples/       exported pages for manual testing (ignored by git)
docs/          design, plan, decisions
```

## Setup

Python 3.13 and Node 24.

```
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
cd frontend && npm install
```

## Run

Two processes: the API on port 8000 and the Vite dev server on 5173, which
proxies `/api` to the API.

```
.venv\Scripts\python -m inkseek serve
cd frontend && npm run dev
```

`python -m inkseek` and the `inkseek` launcher in `.venv\Scripts` run the same
command. Windows Smart App Control can block the launcher after pip rewrites it;
`python -m` runs through the signed interpreter.

Open http://localhost:5173, upload PDF or image exports, watch the status column,
and search once documents are ready. A result opens the page viewer: the page image,
its transcript, links to the neighbouring pages and a download of the original file.
A document's name opens the document view: every page as a thumbnail, each opening
the page viewer. The delete button, in the document list or the document view,
removes a document, its pages and its transcripts from inkseek. Recognition results stay in the cache, so uploading the
same file again is free.

## Import a folder

```
inkseek import "C:\path\to\exports"
```

stores every PDF, PNG and JPEG under the folder, subfolders included, and transcribes
each one with the configured engine before moving on to the next; other files are
ignored. It works like an upload: the original is kept read-only, and a file already
stored is listed as `exists` and left alone. Running it again on the same folder
therefore imports only the new files. A document that failed stays failed;
`inkseek reprocess <id>` retries it. Each file gets one output line, and the exit
code is 1 if any file was rejected or failed.

## Recognition

Pages are transcribed with the Claude API, which needs `ANTHROPIC_API_KEY`. Copy
`.env.example` to `.env` in the repo root and fill in the key; `inkseek` reads `.env`
from the directory it is started in, and a variable already set in the terminal keeps
its value. Without a key every page fails with the SDK's credentials error and the
document is marked failed. `INKSEEK_CLAUDE_MODEL` overrides the model (default
`claude-opus-5-5`).

A second engine sends pages to an open vision model through OpenRouter's chat
completions API. It needs `OPENROUTER_API_KEY` in `.env`, and each request asks
OpenRouter for providers that keep no data and do not train on it.

`INKSEEK_ENGINE` picks the engine the app and the commands use: `claude` (the
default), `claude:<model>` or `openrouter:<model>`, for example
`INKSEEK_ENGINE=openrouter:qwen/qwen3.5-9b`. Search and the page viewer show the
transcripts of the configured engine only, so after a change run

```
inkseek reprocess
```

to transcribe existing documents with it. Pages it has transcribed before are
skipped and cached results are free; documents the server is still processing are
left alone. Switching back to an earlier engine finds its transcripts still there.

To try an engine on one page without the server, store or cache:

```
inkseek recognize samples/page.pdf --page 1
inkseek recognize samples/page.pdf --engine openrouter:qwen/qwen3.5-9b
```

It prints the transcript and logs the token usage of the call.

## Search from the command line

```
inkseek search "second law" --data-dir data
inkseek search eigenvalue incline
```

Every word must match; quote a phrase to require its order. A misspelled word still
finds its page when nothing matches exactly. `inkseek reindex` rebuilds the full-text
index from the stored transcripts.

## Evaluation

```
inkseek eval
inkseek eval --engine claude --engine claude:claude-sonnet-5-5
inkseek eval --engine claude --engine openrouter:qwen/qwen3.5-9b
```

Scores each engine against pages in `eval/` whose transcripts were typed by hand,
and prints character and word error rates per page and overall. See
`eval/README.md` for the layout.

## Checks

Python, from the repo root with the virtual environment active:

```
pytest
ruff check .
ruff format --check .
pyright
```

Frontend, from `frontend/`:

```
npm test
npm run typecheck
npm run lint
```
