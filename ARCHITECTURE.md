# Architecture

Purpose: How do the runtime components fit together? Read when: Changing the graph, module responsibilities or startup.
Last verified: 2026-12-16.

## Overview

The API starts one compiled LangGraph per application and creates short-lived SQLite connections per operation. Blocking provider and database work runs off the event loop. The bundled corpus and both ingestion methods converge on one indexing function. See the [workflow diagram](README.md#workflow).

## Module Map

| Path | Responsibility |
| --- | --- |
| `docs_assistant/api.py` | Request limits, transport contracts, lifecycle, and recording each query result. |
| `docs_assistant/workflow.py` | Query state, prompts, conditional routing, and citation construction. |
| `docs_assistant/provider.py` | DeepSeek JSON calls, local FastEmbed inference, and provider error translation. |
| `docs_assistant/ingestion.py` | UTF-8 decoding, HTML extraction, chunking, provenance and indexing. |
| `docs_assistant/fetch.py` | Validated public HTTPS communication for URL ingestion. |
| `docs_assistant/store.py` | Vector retrieval and SQLite transactions. |

## Graph State

| Field | Lifetime and rule |
| --- | --- |
| `question` | Original user query. It stays fixed for the request. |
| `attempted_queries` | Ordered search strings from analysis and rewrite. A rewrite that cannot produce a distinct query terminates. |
| `retrieval_attempts` | Incremented after each vector search. At most `1 + DOCS_MAX_RETRIES` when the index contains documents. |
| `retrieved`, `relevant` | Replaced for each attempt. The grade node keeps contributing passages in retrieval order. |
| `draft`, `is_grounded` | The generator returns claims with evidence IDs. The verifier checks IDs and judges each claim against its cited passages. |
| `response` | The terminal answer or abstention. The API stores it before returning an `answer_id`. |

## Dependency Rules

- The graph and ingestion depend on a typed provider boundary. Tests substitute model responses at that boundary while exercising the real graph and store.
- The graph owns evidence-based abstention. The HTTP layer translates malformed requests and service errors.
- The same embedding model is used for document and query vectors. The store enforces its identity and vector dimensionality.
- Each process loads the embedding model on first use and shares its encoder across calls. A first-time model download cannot delay API startup or document listing.

## Decisions

- Read [LangGraph and model calls](RESEARCH.md#langgraph-and-model-calls) for the rationale behind the corrective workflow.
- Read [Vector storage](RESEARCH.md#vector-storage) for the index choice and its scaling implications.
- An evidence ID is local to a relevant chunk list. The server maps validated IDs to stable source metadata and assigns citation numbers in display order.

## Growth Signals

- Track corpus size and search latency. Consider an approximate vector index when scans become a meaningful share of query time.
- Track assessment results and provider calls per answered query to test whether rewrites and verification justify their cost.
