# Architecture

Purpose: How do the runtime components fit together? Read when: Changing the graph, module responsibilities or startup.
Last verified: 2026-12-16.

## Overview

The API starts one compiled LangGraph per application and creates short-lived SQLite connections per operation. Blocking provider and database work runs off the event loop. The bundled corpus and both ingestion methods converge on one indexing function. See the [workflow diagram](README.md#workflow).

### Graph State

| Field | Lifetime and rule |
| --- | --- |
| `question` | Original user query. It stays fixed for the request. |
| `attempted_queries` | Ordered search strings from analysis and rewrite. A rewrite that cannot produce a distinct query terminates. |
| `retrieval_attempts` | Incremented after each vector search. At most `1 + DOCS_MAX_RETRIES` when the index contains documents. |
| `retrieved`, `relevant` | Replaced for each attempt. The grade node keeps contributing passages in retrieval order. |
| `draft`, `is_grounded` | The generator returns claims with evidence IDs. The verifier checks IDs and judges each claim against its cited passages. |
| `response` | The terminal answer or abstention. The API stores it before returning an `answer_id`. |

## Module Map

| Path | Responsibility | Public API | Permitted Dependencies |
| --- | --- | --- | --- |
| `docs_assistant/config.py` | Environment and `.env` settings validation. | `Settings` | `pydantic`, `pydantic-settings` |
| `docs_assistant/models.py` | Request, response, citation and document types. | `QueryRequest`, `QueryResponse`, `IngestResponse`, `FeedbackRequest`, `Document`, `Chunk` | `pydantic` |
| `docs_assistant/store.py` | Vector retrieval and SQLite transactions. | `VectorStore`, `IndexMismatchError` | `models`, `provider` (`ProviderError`), `numpy`, `sqlite3` |
| `docs_assistant/provider.py` | DeepSeek JSON calls, local FastEmbed inference and error mapping. | `ModelProvider`, `DeepSeekProvider`, `ProviderError` | `config`, `fastembed`, `openai`, `pydantic` |
| `docs_assistant/ingestion.py` | Decoding, HTML extraction, chunking and indexing. | `load_upload`, `decode_document`, `split_document`, `ingest_document`, `DocumentError`, `MAX_DOCUMENT_BYTES` | `models`, `provider`, `store`, `beautifulsoup4` |
| `docs_assistant/fetch.py` | Validated public HTTPS communication for URL ingestion. | `fetch_document` | `ingestion`, `models`, `urllib3` |
| `docs_assistant/workflow.py` | Query state, prompts, routing and citation assembly. | `build_workflow`, `RagState`, `SearchQuery`, `Grades`, `Draft`, `GroundingVerdict` | `config`, `models`, `provider`, `store`, `langgraph`, `pydantic` |
| `docs_assistant/api.py` | Request limits, HTTP contracts, lifecycle and answer recording. | `create_app`, `app`, `Assistant` | `config`, `fetch`, `ingestion`, `models`, `provider`, `store`, `workflow`, `fastapi`, `starlette` |
| `docs_assistant/seed.py` | CLI seeding of bundled `corpus/` guides. | `main` | `config`, `ingestion`, `provider`, `store` |

## Dependency Rules

- The graph and ingestion depend on a typed provider boundary. Tests substitute model responses at that boundary while exercising the real graph and store.
- The graph owns evidence-based abstention. The HTTP layer translates malformed requests and service errors.
- The same embedding model is used for document and query vectors. The store enforces its identity and vector dimensionality.
- Each process loads the embedding model on first use and shares its encoder across calls. A first-time model download cannot delay API startup or document listing.

## Where New Code Goes

- HTTP routes, status codes and body limits go in `docs_assistant/api.py` with schemas in `docs_assistant/models.py`.
- Graph nodes, prompts and routing rules go in `docs_assistant/workflow.py`.
- Remote fetch validation and document chunking go in `docs_assistant/fetch.py` and `docs_assistant/ingestion.py`.
- Persistence, schema changes and vector scoring go in `docs_assistant/store.py`.
- Model client adapters and local embedding setup go in `docs_assistant/provider.py`.

## Decisions

- Read [LangGraph and model calls](RESEARCH.md#langgraph-and-model-calls-2026-12-16) for the rationale behind the corrective workflow.
- Read [Vector storage](RESEARCH.md#vector-storage-2026-12-16) for the index choice and its scaling implications.
- An evidence ID is local to a relevant chunk list. The server maps validated IDs to stable source metadata and assigns citation numbers in display order.

## Growth Signals

- Track corpus size and search latency. Consider an approximate vector index when scans become a meaningful share of query time.
- Track assessment results and provider calls per answered query to test whether rewrites and verification justify their cost.
