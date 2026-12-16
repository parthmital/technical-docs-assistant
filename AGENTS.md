# Agent Guide

Purpose: Which commands and conventions apply to changes in this repository? Read when: Changing code or documentation.
Last verified: 2026-12-16.

## Commands

- Install with `uv sync --locked`.
- Seed with `uv run --locked python -m docs_assistant.seed`.
- Run with `uv run --locked uvicorn docs_assistant.api:app --host 127.0.0.1 --port 8000`.
- Test with `uv run --locked pytest -q` or target a file with `uv run --locked pytest -q tests/test_api.py`.
- Lint with `uv run --locked ruff check docs_assistant tests scripts`.
- Check formatting with `uv run --locked ruff format --check docs_assistant tests scripts`.
- Type-check with `uv run --locked mypy`.

## Conventions

| Kind | Convention | Example | Exceptions |
| --- | --- | --- | --- |
| Python files and functions | Use snake case. Start commands with verbs. | `evaluate_answers.py`, `split_document` | None. |
| Python types | Use PascalCase. | `QueryResponse` | None. |
| Python constants and environment settings | Use upper snake case. | `DOCS_TOP_K` | `app` module instance. |
| SQL identifiers | Use snake case. Use plural entity tables. | `answer_id`, `documents` | `feedback` table name. |
| Corpus file names | Use kebab case. | `request-files.md` | `sources.json`. |

- Keep credentials in the environment or `.env`. Keep network and provider errors distinct from evidence-based abstention.
- Transform the request and response contract only after updating the matching API tests and README examples.
- Keep live model calls out of the deterministic test suite. Use the evaluation runner to measure the configured provider.

## Docs

- Read [README.md](README.md) for setup, API contracts and evaluation.
- Read [ARCHITECTURE.md](ARCHITECTURE.md) before changing module boundaries or graph routing.
- Read [DATABASE.md](DATABASE.md) before changing storage.
- Read [RESEARCH.md](RESEARCH.md) when revisiting stack choices.
- Read [SECURITY.md](SECURITY.md) before changing ingestion or deployment assumptions.
