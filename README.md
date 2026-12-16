# Technical Documentation Assistant

A retrieval-augmented assistant for developers looking up FastAPI behaviour. Ask a question, get an answer with numbered citations and inspect the exact excerpts behind it. A LangGraph workflow grades retrieved chunks, changes the search when all chunks are irrelevant, and abstains when the evidence cannot support an answer.

## Contents

- [Quick Start](#quick-start)
- [Tech Stack](#tech-stack)
- [Workflow](#workflow)
- [Configuration](#configuration)
- [API](#api)
- [Design Decisions](#design-decisions)
- [Testing](#testing)
- [Documentation](#documentation)

## Quick Start

Run from the repository root with Python 3.12 to 3.14, [uv](https://docs.astral.sh/uv/getting-started/installation/) and a [DeepSeek API key](https://api-docs.deepseek.com/) with available API balance. The lockfile pins the dependencies. The first indexing run downloads the local embedding model.

```powershell
uv sync --locked
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

On macOS or Linux, run `test -f .env || cp .env.example .env`. Set `DEEPSEEK_API_KEY` in `.env`, then index the four bundled guides and start the API.

```text
uv run --locked python -m docs_assistant.seed
uv run --locked uvicorn docs_assistant.api:app --host 127.0.0.1 --port 8000
```

Open [the interactive API docs](http://127.0.0.1:8000/docs) and try `POST /query` with `{"question":"How do I stop a request with a 404?"}`. Re-running the seed command skips identical documents. Indexing and listing documents work without a chat key. Queries against a populated index require the key.

## Tech Stack

Locked package versions come from `uv.lock` alongside `pyproject.toml`.

| Component | Version | Purpose | Where Used |
| --- | --- | --- | --- |
| Python | `>=3.12,<3.15` | Application runtime and standard library | `docs_assistant/`, `tests/`, `scripts/` |
| SQLite (`sqlite3`) | Python standard library | Persistent store for metadata, vectors, answers and feedback | `docs_assistant/store.py` |
| FastAPI | `0.168.1` (`>=0.121,<1`) | HTTP routes, OpenAPI schema and exception handlers | `docs_assistant/api.py` |
| Starlette | `1.10.0` (`>=0.49,<2`) | ASGI body-limit middleware, `UploadFile` and threadpool | `docs_assistant/api.py` |
| Uvicorn | `0.57.0` (`>=0.34,<1`) | ASGI server for running the API | Runtime CLI |
| `python-multipart` | `0.0.34` (`>=0.0.22,<1`) | Multipart form parsing for file uploads | `docs_assistant/api.py` |
| `urllib3` | `2.8.1` (`>=2.6,<3`) | IP-pinned HTTPS pool with custom SNI and no redirects | `docs_assistant/fetch.py` |
| LangGraph | `1.3.3` (`>=1.0,<2`) | Stateful graph for retrieval, grading, rewriting and verification | `docs_assistant/workflow.py` |
| OpenAI Python SDK | `2.54.0` (`>=2,<3`) | OpenAI-compatible JSON chat client for DeepSeek (`deepseek-flash` default) | `docs_assistant/provider.py` |
| FastEmbed | `0.9.1` (`>=0.9.1,<0.10`) | Local CPU ONNX embeddings (`BAAI/bge-small-en-v1.5` default) | `docs_assistant/provider.py` |
| NumPy | `2.5.5` (`>=2.1,<3`) | Vector L2 normalisation and exact cosine similarity | `docs_assistant/store.py` |
| Pydantic | `2.14.4` (`>=2.10,<3`) | API contracts and strict JSON validation | `docs_assistant/models.py`, `provider.py`, `workflow.py` |
| `pydantic-settings` | `2.16.4` (`>=2.7,<3`) | Typed environment and `.env` configuration | `docs_assistant/config.py` |
| Beautiful Soup 4 | `4.15.0` (`>=4.13,<5`) | HTML tag stripping and text extraction | `docs_assistant/ingestion.py` |
| `uv` | Lockfile manager | Locked environment sync and script runner | `pyproject.toml`, `uv.lock` |
| `pytest` | `9.2.0` (`>=8.3,<10`) | Automated unit and API contract tests | `tests/` |
| HTTPX | `0.29.0` (`>=0.28,<1`) | `TestClient`, HTTP mock transport and evaluation client | `tests/`, `scripts/evaluate_answers.py` |
| Ruff | `0.17.7` (`>=0.11,<1`) | Linting and code formatting | `docs_assistant/`, `tests/`, `scripts/` |
| `mypy` | `2.4.1` (`>=1.15,<3`) | Strict static type checking | `docs_assistant/` |

## Workflow

```mermaid
flowchart TD
    Start([Question]) --> Index{Index has documents?}
    Index -- Yes --> Analyse[Analyse query]
    Index -- No --> Abstain[Return insufficient evidence]
    Analyse --> Retrieve[Retrieve top-k vector matches]
    Retrieve --> Grade[Grade each chunk]
    Grade -- Any relevant --> Generate[Draft claims using relevant chunks]
    Grade -- None relevant and retries left --> Rewrite[Rewrite search query]
    Grade -- Retry limit reached --> Abstain
    Rewrite -- Distinct query --> Retrieve
    Rewrite -- Repeated query --> Abstain
    Generate --> Verify[Check citations and claim support]
    Verify -- Supported --> Answer[Return cited answer]
    Verify -- Insufficient --> Abstain
```

The original question remains fixed for grading and generation. Each retrieval increments the attempt count. The index supplies candidates by cosine similarity, and an LLM classifies every candidate in one structured call. The generation node sees only the relevant chunks. The verifier checks that each claim's citations exist and that the cited evidence supports the claim. The response includes the exact indexed excerpt for each citation.

## Configuration

| Variable | Required | Format | Default | Safe Example | Purpose and Security Notes |
| --- | --- | --- | --- | --- | --- |
| `DEEPSEEK_API_KEY` | For `/query` | Secret string | Empty | `sk-example-key` | DeepSeek API key for chat calls. Keep in environment or `.env`, never commit. |
| `DOCS_CHAT_MODEL` | Optional | Model name | `deepseek-flash` | `deepseek-flash` | Chat model supporting JSON Output for analysis, grading, rewriting, drafting and verification. |
| `DOCS_EMBEDDING_MODEL` | Optional | FastEmbed ID | `BAAI/bge-small-en-v1.5` | `BAAI/bge-small-en-v1.5` | Local CPU embedding model cached under `.cache/fastembed`. Changing requires a fresh `DOCS_DB_PATH`. |
| `DOCS_DB_PATH` | Optional | File path | `data/assistant.sqlite3` | `data/assistant.sqlite3` | Local SQLite store for documents, vectors, answers and feedback. Apply filesystem controls. |
| `DOCS_TOP_K` | Optional | Integer `1` to `12` | `5` | `5` | Candidate passages retrieved per search attempt. |
| `DOCS_MAX_RETRIES` | Optional | Integer `0` to `3` | `2` | `2` | Additional rewritten searches after an irrelevant retrieval. |

## API

The application serves a single trusted local user with no authentication. Examples below use Bash syntax. Swagger UI at `/docs` exposes the same operations, including both ingestion formats.

| Method and path | Input | Result |
| --- | --- | --- |
| `GET /health` | None | `200` with `{"status":"ok"}` when the process has started. |
| `POST /query` | JSON `question` (1 to 2,000 trimmed chars) | `200` with status `answered` or `insufficient_evidence`. |
| `POST /ingest` | Multipart `file` or JSON `url` (1 to 2,048 trimmed chars) | `201` when indexed. `200` if already indexed. |
| `GET /documents` | None | `200` with indexed document metadata. |
| `POST /feedback` | JSON `answer_id` (UUID), `rating` (`up` or `down`) and optional `comment` (up to 2,000 trimmed chars) | `200` when saved. `404` for an unknown answer ID. Re-submitting updates the rating. |

Request schemas reject extra fields with `422`. Validation errors use `422`, unsupported types or compressed remote responses use `415`, and payloads exceeding 256 KiB (or documents exceeding 512 chunks) use `413`. Upstream failures return `502`, `503` or `504` as applicable. A missing DeepSeek key or insufficient API balance returns `503`. A provider failure is separate from a successful query that found insufficient evidence.

### Ask a question

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"How do I stop a request with a 404?"}'
```

Illustrative response. Hashes and the answer ID are examples. Generated wording can vary.

```json
{
  "answer_id": "b7e4820c-9882-4b8e-9f0c-19ada844422b",
  "status": "answered",
  "answer": "Raise `HTTPException(status_code=404, detail=\"Item not found.\")`.\n\n[1]",
  "sources": [{
    "citation": 1,
    "document_id": "<document-sha256>",
    "chunk_id": "<document-sha256>:0001",
    "title": "FastAPI error handling",
    "section": "FastAPI error handling > Raise an HTTP error",
    "url": "https://fastapi.tiangolo.com/tutorial/handling-errors/",
    "excerpt": "<full indexed passage containing the HTTPException example>"
  }],
  "retrieval_attempts": 1
}
```

An unsupported query returns `status: insufficient_evidence`, an abstention message, and `sources: []`. An empty index returns zero retrieval attempts.

### Ingest and list documents

```bash
curl -s http://127.0.0.1:8000/ingest -F 'file=@corpus/request-files.md'
curl -s http://127.0.0.1:8000/ingest -H 'Content-Type: application/json' \
  -d '{"url":"https://fastapi.tiangolo.com/tutorial/handling-errors/"}'
curl -s http://127.0.0.1:8000/documents
```

An ingest response has shape `{"document":{"document_id":"<sha256>","title":"FastAPI file uploads","url":null,"chunk_count":4},"created":true}`. The listing returns an array of these `document` objects. Ingestion accepts UTF-8 Markdown, text or HTML up to 256 KiB. URL ingestion requires a direct public HTTPS URL and retains it in citations. Upload citations use the local title, section and chunk ID.

### Submit feedback

Use the `answer_id` from your own `/query` response.

```bash
curl -s http://127.0.0.1:8000/feedback -H 'Content-Type: application/json' \
  -d '{"answer_id":"b7e4820c-9882-4b8e-9f0c-19ada844422b","rating":"up","comment":"The source was useful."}'
```

Example response `{"answer_id":"b7e4820c-9882-4b8e-9f0c-19ada844422b","rating":"up","comment":"The source was useful."}`.

## Design Decisions

- **Corpus and chunks.** The corpus contains four original reference notes with links to the corresponding FastAPI documentation. Markdown heading paths keep API concepts distinct. Sections of up to 1,600 characters remain intact. Longer sections split at paragraph or code boundaries when possible, with up to 200 characters of overlap when a cut falls inside a block. The title and heading path go into the embedding input, while the passage itself stays available for citations.
- **Embeddings and vector storage.** FastEmbed runs the quantised English BGE model on the CPU and produces 384-dimensional vectors. Local embedding avoids a second API key and keeps ingestion local after the first model download. SQLite persists normalised vectors and source metadata atomically. NumPy calculates exact cosine similarity across the small corpus. Search cost grows linearly with the number of chunks. See [Vector storage](RESEARCH.md#vector-storage-2026-12-16).
- **Correction and grounding.** Grading improves precision after semantic retrieval. A rewrite can recover mismatches in terminology, but it adds provider calls and can still miss evidence. The extra verification call can reduce unsupported answers and can reject valid ones. The same model performs both generation and verification, so their errors can correlate.
- **Assumptions and next steps.** Questions are independent and the indexed corpus defines the assistant's scope. Next steps are measuring retrieval recall and claim support on a larger labelled set, comparing dense retrieval with a dense-plus-keyword baseline, and reviewing feedback to address recurring omissions and citation errors before expanding the corpus.

## Testing

```text
uv run --locked pytest -q
uv run --locked ruff check docs_assistant tests scripts
uv run --locked ruff format --check docs_assistant tests scripts
uv run --locked mypy
```

The tests use controlled model responses and exercise real graph routing, SQLite transactions, DeepSeek request and response handling, and the FastAPI request contracts. They require no provider key. The seven checked-in [evaluation cases](evaluation/cases.json) cover direct, paraphrased, multi-source and unsupported questions. After seeding and starting the API with your key, run the live evaluation against the bundled corpus.

```text
uv run --locked python scripts/evaluate_answers.py --base-url http://127.0.0.1:8000
```

The live run on 2026-12-16 passed all seven cases with `deepseek-flash` and `BAAI/bge-small-en-v1.5`. Five questions returned cited answers and two returned insufficient evidence. The runner checks status, source coverage and expected terms. Review the returned claims and excerpts when assessing answer quality.

## Documentation

| Document | Read when |
| --- | --- |
| [Agent guide](AGENTS.md) | You are changing code and need the project conventions. |
| [Architecture](ARCHITECTURE.md) | You are changing the graph, index or application boundaries. |
| [Database](DATABASE.md) | You are changing persistence or re-indexing the corpus. |
| [Research](RESEARCH.md) | You are reviewing the evidence behind the technology choices. |
| [Security](SECURITY.md) | You are reviewing input boundaries, provider data flow or deployment assumptions. |
