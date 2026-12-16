# Database

Purpose: What persists, and what rules keep it consistent? Read when: Changing the schema, index or feedback storage.
Last verified: 2026-12-16.

## Stores

| Store | Engine | Contents | Config Path |
| --- | --- | --- | --- |
| Assistant database | SQLite (Python standard library `sqlite3`, WAL mode) | Index settings, documents, chunk text, float32 vectors, answers and feedback | `DOCS_DB_PATH` (default `data/assistant.sqlite3`), schema in [store.py](docs_assistant/store.py#L19-L37) |

## Entities

| Entity | Key | Relevant Columns and Relations | Schema |
| --- | --- | --- | --- |
| `index_settings` | `key` | `key`, `value` | [store.py](docs_assistant/store.py#L20-L22) |
| `documents` | `document_id` | `document_id` (SHA-256), `title`, `url`, `chunk_count` | [store.py](docs_assistant/store.py#L23-L25) |
| `chunks` | `chunk_id` | `chunk_id` (`document_id:0001`), `document_id` (references `documents`), `section`, `text`, `embedding` (little-endian float32 BLOB) | [store.py](docs_assistant/store.py#L26-L29) |
| `answers` | `answer_id` | `answer_id` (UUID), `question`, `response_json` (serialised `QueryResponse`) | [store.py](docs_assistant/store.py#L30-L32) |
| `feedback` | `answer_id` | `answer_id` (references `answers`), `rating`, `comment` | [store.py](docs_assistant/store.py#L33-L36) |

## Invariants

- **Embedding identity and dimension.** `index_settings` stores `embedding_model` and `embedding_dimension`. Enforced in code by `VectorStore._check_setting` and `VectorStore.search`, which raise `IndexMismatchError` (`503`) on mismatch.
- **Document deduplication and atomic chunks.** `document_id` is the SHA-256 of canonical `[title, url, text]` (`ingest_document`). Enforced by `documents` primary key and a `BEGIN IMMEDIATE` transaction in `VectorStore.add_document` after embeddings succeed.
- **Referential integrity and rating domain.** Foreign keys (`PRAGMA foreign_keys = ON`) link `chunks` to `documents` and `feedback` to `answers`, and `CHECK (rating IN ('up', 'down'))` validates ratings in SQLite. Resubmitting feedback updates the existing row via `ON CONFLICT (answer_id) DO UPDATE`.

## Indexes and Queries

Cosine search loads the vector rows and computes a dot product against the normalised query. Equal scores are ordered by `chunk_id`. Documents and chunks are inserted in a single transaction after successful embedding. Concurrent identical uploads may both call the embedding provider, and the write transaction serialises the final insert to keep a single document.

## Data Lifecycle

Use `DOCS_DB_PATH` with a new filename when changing `DOCS_EMBEDDING_MODEL` or replacing an earlier index. Run the seed command and re-ingest any extra sources into the new index. The previous database retains the old answers and feedback. There is no automatic retention or delete endpoint. See [Security](SECURITY.md) for data-handling assumptions.
