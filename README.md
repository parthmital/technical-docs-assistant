# Technical Documentation Assistant

A retrieval-augmented assistant for developers looking up FastAPI behaviour. Ask a question, get an answer with numbered citations and inspect the exact excerpts behind it. A LangGraph workflow grades retrieved chunks, changes the search when all chunks are irrelevant, and abstains when the evidence cannot support an answer.

## Contents

- [Quick Start](#quick-start)
- [Tech Stack](#tech-stack)
- [Workflow](#workflow)
- [Configuration](#configuration)
- [API](#api)
- [Live Query Examples](#live-query-examples)
- [Design Decisions](#design-decisions)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Assignment Coverage](#assignment-coverage)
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

The seed prints four documents and 13 indexed passages on a fresh database. Re-running it skips identical documents. Open [the interactive API docs](http://127.0.0.1:8000/docs), select `POST /query`, and try `{"question":"Which should I choose for a large FastAPI upload, bytes or UploadFile, and why?"}`. Indexing and listing documents work without a chat key. Queries against a populated index require the key.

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

`RagState` carries the original question, search history, retrieval count, current candidates, relevant chunks, draft claims, grounding verdict and final response. Grading and generation use the original question to preserve its intent across rewrites. Each vector search increments the counter. After an all-irrelevant grade, a distinct rewrite can trigger another search until the budget is spent. The default allows one initial search and two retries. A repeated search or an unsupported draft ends in abstention. See the [state schema](ARCHITECTURE.md#graph-state).

The LLM classifies every candidate in one structured call, and the server checks that each candidate received exactly one grade. Generation sees only relevant chunks. The verifier checks that each claim has valid citation IDs and judges whether those passages support every claim and collectively answer the question. The server adds citation numbers and returns the exact indexed excerpts.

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

Request schemas reject extra JSON fields with `422`. Malformed multipart requests can return `400`. Unsupported types or compressed remote responses return `415`. Documents over 256 KiB or 512 chunks return `413`. The overall request body limit is 272 KiB to allow multipart overhead. Upstream failures return `502`, `503` or `504` as applicable. A missing DeepSeek key or insufficient API balance returns `503`. Evidence-based abstention returns `200` with `status: insufficient_evidence` and an empty `sources` array. An empty index reports zero retrieval attempts.

### Ask a question

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"Which should I choose for a large FastAPI upload, bytes or UploadFile, and why?"}'
```

See [live query examples](#live-query-examples) for the captured response, including its citation and indexed excerpt.

### Ingest and list documents

```bash
curl -s http://127.0.0.1:8000/ingest -F 'file=@corpus/request-files.md'
curl -s http://127.0.0.1:8000/ingest -H 'Content-Type: application/json' \
  -d '{"url":"https://fastapi.tiangolo.com/tutorial/handling-errors/"}'
curl -s http://127.0.0.1:8000/documents
```

An upload of `corpus/request-files.md` returns `201` and `created: true` the first time it is uploaded, even if the seeded, URL-attributed copy exists. Repeating the same upload returns `200` with `created: false`. Both responses wrap document metadata under `document`. `GET /documents` returns those metadata objects as an array. Ingestion accepts UTF-8 Markdown, text or HTML up to 256 KiB. URL ingestion requires a direct public HTTPS URL and retains it in citations. Upload citations use the local title, section and chunk ID, with `url: null`. See the [captured endpoint responses](evaluation/api-examples.json).

### Submit feedback

Replace `<answer-id>` with the `answer_id` from your own `/query` response.

```bash
curl -s http://127.0.0.1:8000/feedback -H 'Content-Type: application/json' \
  -d '{"answer_id":"<answer-id>","rating":"up","comment":"The source was useful."}'
```

The `200` response echoes the saved answer ID, rating and comment. The [captured feedback example](evaluation/api-examples.json) includes the response body and an update to the same answer.

## Live Query Examples

The [full live responses](evaluation/live-responses.json) include the five answered queries, both abstentions, the generated text, source IDs, URLs and verbatim indexed passages. The requests and expected outcomes are in [the case file](evaluation/cases.json). Answer IDs and wording can vary between runs.

| Query | Captured result | Attempts |
| --- | --- | ---: |
| Which should I choose for a large FastAPI upload, `bytes` or `UploadFile`, and why? | Recommends `UploadFile` and explains memory-to-disk spooling. Cites the upload guide. | 1 |
| I need to send a picture and its caption together. What encoding and FastAPI field declarations should I use? | Explains `multipart/form-data`, `Form()` and the file parameter. Cites two sections of the upload guide. | 1 |
| Which `Depends` scope lets a streaming response keep using a yielded resource until the response is sent? | Identifies `scope="request"` and explains cleanup timing. Cites the yield dependencies guide. | 1 |
| How do I return a filtered public user object on success and return a 404 if the record is missing? | Gives `response_model` and `HTTPException(status_code=404)`. Cites the response model and error handling guides. | 1 |
| Which exception and HTTP status does FastAPI normally use for a request body that fails validation? | Gives `RequestValidationError`, HTTP 422 and the `detail` field. Cites the error handling guide. | 1 |
| Exactly how many bytes does this version of Starlette allow in a spooled upload before it moves to disk? | Returns `insufficient_evidence`. The upload guide explains spooling without specifying a byte threshold. | 1 |
| What is the orbital period of Neptune in Earth years? | Returns `insufficient_evidence` after the full retry budget. | 3 |

The streaming cleanup query returned this HTTP `200` response. The numbered marker links the answer to the exact indexed passage.

```json
{
  "answer_id": "990d2ea6-2e06-4161-89e5-3005cf3089a7",
  "status": "answered",
  "answer": "`Depends()` defaults to `scope=\"request\"` for dependencies with `yield`, and its exit code runs after the response is sent, allowing a `StreamingResponse` to keep using the resource while streaming.\n\n[1]",
  "sources": [
    {
      "citation": 1,
      "document_id": "996a7daf1aa41ed3331b0a18de7a388123313cfe55f3dae9da89d6b8d78a273c",
      "chunk_id": "996a7daf1aa41ed3331b0a18de7a388123313cfe55f3dae9da89d6b8d78a273c:0002",
      "title": "FastAPI dependencies with yield",
      "section": "FastAPI dependencies with yield > Request scope and streaming",
      "url": "https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/",
      "excerpt": "For a dependency with `yield`, `Depends()` defaults to `scope=\"request\"`. Its exit code runs after the response is sent. This lets a `StreamingResponse` continue to use a dependency resource while streaming. With `scope=\"function\"`, its exit code runs after the path operation function returns and before the response is sent. Use function scope when the response no longer needs the resource."
    }
  ],
  "retrieval_attempts": 1
}
```

The Neptune query also returned HTTP `200`, with this abstention response.

```json
{
  "answer_id": "4aaec097-2ce9-4497-ab87-ac29b83ad854",
  "status": "insufficient_evidence",
  "answer": "I don't know based on the indexed documentation.",
  "sources": [],
  "retrieval_attempts": 3
}
```

## Design Decisions

| Decision | Rationale and trade-off |
| --- | --- |
| Four FastAPI reference notes with canonical source URLs | Uploads, yield dependencies, errors and response models cover distinct concepts and support questions that span guides. Curated, bundled notes keep the demo reproducible across upstream edits and make every indexed passage reviewable. Live page ingestion remains available when a reviewer wants current content. |
| Heading-aware chunks with a 1,600-character cap | Keep related prose and code together. Split long sections at paragraph or fence boundaries where possible and reuse up to 200 characters when forced to split inside a block. Whole pages would bury individual API rules. Fixed windows could separate a code sample from its explanation. Character limits are simple and model-independent, with no exact token-budget guarantee. Embed the title and heading path alongside the body. Return the original indexed passage as evidence. |
| FastEmbed with `BAAI/bge-small-en-v1.5` | The quantised English model runs on CPU and emits 384-dimensional vectors. Local inference keeps indexing independent of hosted embedding credentials after the initial download. A hosted model would add an external data transfer and service dependency. Dense retrieval helps with paraphrases. Keyword or hybrid retrieval could improve recall for rare identifiers. |
| SQLite with exact cosine search in NumPy | Normalised vectors, metadata, answers and feedback live in one transactional file. The full scan provides exact ranking and deterministic tie-breaking for a small corpus. Chroma would add another store, and a FAISS index would still need application-managed metadata and persistence coordination. The scan and sort become more expensive as the corpus grows. [Vector storage](RESEARCH.md#vector-storage-2026-12-16) |
| Explicit LangGraph routing with a fixed user question | A typed state and conditional edges make retry limits and stop conditions inspectable. Query analysis expands technical terms without changing the question used for grading. One-shot retrieval cannot recover an all-irrelevant first search. Unbounded agent routing would make cost and stopping behaviour harder to predict. A separate query classification step would add a model decision without changing any downstream policy. |
| DeepSeek Flash with structured JSON | One accessible key supports all chat nodes. DeepSeek exposes JSON Output through the OpenAI-compatible adapter. Pydantic validates response shapes, and the graph enforces grading coverage and valid citation IDs. A second chat provider or reasoning model would add configuration or inference overhead. Provider or quota failures get explicit HTTP errors. [LangGraph and model calls](RESEARCH.md#langgraph-and-model-calls-2026-12-16) |
| Batched binary grading and claim-level grounding | Grading all candidates together reduces round trips. Filtering keeps unrelated chunks out of generation. Using the server's source metadata avoids model-invented URLs, and a separate verification step tests claim support before publishing. The extra call increases latency, can reject a valid draft, and shares model failure modes with the generator. |
| FastAPI, explicit seeding and persisted feedback | FastAPI gives the brief's HTTP interface and interactive OpenAPI docs. Explicit seeding keeps ingestion inspectable and avoids a model download on API startup. SQLite stores the answer before returning its ID and applies one updatable rating per answer so feedback survives a restart without a separate service. |
| Corpus-only fallback and independent requests | Abstention preserves the indexed evidence boundary. Automatic web search would introduce source drift and another external dependency. Session memory would require resolving follow-ups without accidentally treating prior generated text as evidence. Swagger UI provides an interactive demo without a separate frontend process. |

### Assumptions and Improvements

- The default deployment is one trusted local user asking independent English questions about the indexed documents. Upstream documentation can change after a note was written. The cited section and excerpt remain available for review.
- The next quality experiments would measure retrieval recall and claim support on a larger labelled set, compare dense retrieval with a dense-plus-keyword baseline, and use saved ratings to find recurring omissions. An independent verifier would help measure correlated errors. Capacity and cost benchmarks are outside this small evaluation.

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

All seven [live query cases](#live-query-examples) passed on 2026-12-17 with `deepseek-flash` and `BAAI/bge-small-en-v1.5`. The runner checks status, expected source coverage and expected terms. The review also matched every cited passage to its indexed text and checked that it supported the corresponding claims. This evaluation covers seven specific scenarios on the bundled corpus.

## Troubleshooting

| Symptom | Check and resolution |
| --- | --- |
| `/documents` is empty | Run the seed command from the repository root. Check that the seed and server use the same `DOCS_DB_PATH`. |
| `/query` returns `503` | Read the response `detail`. Check `DEEPSEEK_API_KEY`, provider connectivity or quota, and that the embedding model is available. The first seed needs access to the model download. |
| Startup reports an index settings mismatch | Point `DOCS_DB_PATH` to a new file when changing the embedding model, then seed again. The existing database keeps its prior documents, answers and feedback. |
| URL ingestion rejects a redirect or media type | Use the final public HTTPS URL for UTF-8 Markdown, text or HTML, or upload a local file. |

## Assignment Coverage

| Required outcome | Where to inspect or reproduce it |
| --- | --- |
| Three to five technical documents with source provenance | [Four bundled guides](corpus/sources.json), yielding 13 passages with the default chunking settings. |
| LangGraph `StateGraph` for query analysis, top-k retrieval, relevance grading and cited generation | [Workflow diagram and state flow](#workflow) and [graph implementation](docs_assistant/workflow.py). |
| Conditional rewrite, bounded retrieval retries and insufficient-evidence response | [Routing tests](tests/test_api.py) cover successful recovery on the second search, exhausted retries and duplicate rewrites. The live report includes both unsupported and out-of-domain questions. |
| File and URL ingestion, technical chunking, embeddings and vector persistence | [Ingestion implementation](docs_assistant/ingestion.py), [vector store](docs_assistant/store.py), and [design rationale](#design-decisions). |
| Working FastAPI app with `/query`, `/ingest`, `/documents` and `/feedback` | [Local launch instructions](#quick-start), [API contracts](#api), and [captured examples](evaluation/api-examples.json). |
| README covering setup, dependencies, API key, examples, architecture, assumptions and trade-offs | [Setup](#quick-start), [configuration](#configuration), [live examples](#live-query-examples) and [write-up](#design-decisions). |
| Optional hallucination check | `verify_grounding` rejects invalid citation IDs and claims that the indexed evidence cannot support. [Grounding tests](tests/test_api.py) exercise both paths. |

## Documentation

| Document | Read when |
| --- | --- |
| [Agent guide](AGENTS.md) | You are changing code and need the project conventions. |
| [Architecture](ARCHITECTURE.md) | You are changing the graph, index or application boundaries. |
| [Database](DATABASE.md) | You are changing persistence or re-indexing the corpus. |
| [Research](RESEARCH.md) | You are reviewing the evidence behind the technology choices. |
| [Security](SECURITY.md) | You are reviewing input boundaries, provider data flow or deployment assumptions. |
