# Database

Purpose: What persists, and what rules keep it consistent? Read when: Changing the schema, index or feedback storage.
Last verified: 2026-12-16.

## Stores

The application creates one SQLite database at `DOCS_DB_PATH`. It uses write-ahead logging and enables foreign keys on each connection. The schema lives in [store.py](docs_assistant/store.py).

## Entities and Invariants

| Entity | Identifier and invariant |
| --- | --- |
| `index_settings` | Keys hold the embedding model and vector dimension. A mismatch requires a fresh index. |
| `documents` | SHA-256 of the title, source URL and normalised text. An exact repeat reuses the existing document. A changed source form can create another snapshot. |
| `chunks` | Document ID and one-based position. Passage text and normalised little-endian float32 vectors commit with the parent document. |
| `answers` | UUID returned by `/query`. Stores the question and response JSON, including citations. |
| `feedback` | One rating per existing answer UUID. Resubmission updates the rating and comment. |

## Indexes and Queries

Cosine search loads the vector rows and computes a dot product against the normalised query. Equal scores are ordered by chunk ID. Documents and chunks are inserted in a single transaction after successful embedding. Concurrent identical uploads may both call the provider. A write transaction serialises the final insert and keeps a single document.

## Data Lifecycle

Use `DOCS_DB_PATH` with a new filename when moving an existing index from OpenAI embeddings to BGE or changing embedding models later. Run the seed command and re-ingest any extra sources into the new index. The previous database retains the old answers and feedback. There is no automatic retention or delete endpoint. See [Security](SECURITY.md) for data-handling assumptions.
