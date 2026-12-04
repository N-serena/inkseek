# inkseek

Search across handwritten notes exported as PDF or images.

## Layout

```
src/inkseek/   Python package: store, processing, engines, search, API
tests/         Python tests
frontend/      Vite + React + TypeScript web UI
samples/       exported pages for manual testing (ignored by git)
docs/          design, plan, decisions
```

## Setup

Python 3.13 and Node 24.

```
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
cd frontend && npm install
```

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
