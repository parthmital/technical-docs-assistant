import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from docs_assistant.models import (
    Chunk,
    DocumentInfo,
    FeedbackRequest,
    FeedbackResponse,
    IngestResponse,
    QueryResponse,
)
from docs_assistant.provider import ProviderError

SCHEMA = """
CREATE TABLE IF NOT EXISTS index_settings (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT, chunk_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(document_id),
    section TEXT NOT NULL, text TEXT NOT NULL, embedding BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
    answer_id TEXT PRIMARY KEY, question TEXT NOT NULL, response_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    answer_id TEXT PRIMARY KEY REFERENCES answers(answer_id),
    rating TEXT NOT NULL CHECK (rating IN ('up', 'down')), comment TEXT
);
"""


class IndexMismatchError(RuntimeError):
    pass


class VectorStore:
    """Persist vectors and metadata together, then perform exact cosine search."""

    def __init__(self, path: Path, embedding_model: str) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)
            connection.execute("BEGIN IMMEDIATE")
            self._check_setting(connection, "embedding_model", embedding_model)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    @staticmethod
    def _check_setting(connection: sqlite3.Connection, key: str, value: str) -> None:
        connection.execute(
            "INSERT OR IGNORE INTO index_settings VALUES (?, ?)", (key, value)
        )
        stored = connection.execute(
            "SELECT value FROM index_settings WHERE key = ?", (key,)
        ).fetchone()
        if stored["value"] != value:
            raise IndexMismatchError(
                f"The index setting {key} changed. Use a fresh DOCS_DB_PATH."
            )

    def find_document(self, document_id: str) -> DocumentInfo | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
            return DocumentInfo.model_validate(dict(row)) if row else None

    def list_documents(self) -> list[DocumentInfo]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM documents ORDER BY title, document_id"
            )
            return [DocumentInfo.model_validate(dict(row)) for row in rows]

    def has_documents(self) -> bool:
        with self._connect() as connection:
            return (
                connection.execute("SELECT 1 FROM documents LIMIT 1").fetchone()
                is not None
            )

    def add_document(
        self, document: DocumentInfo, chunks: list[Chunk], vectors: list[list[float]]
    ) -> IngestResponse:
        if len(vectors) != len(chunks) or not chunks:
            raise ProviderError("The vectors do not match the document chunks.")
        embeddings = [_normalise(vector) for vector in vectors]
        dimension = embeddings[0].size
        if any(vector.size != dimension for vector in embeddings):
            raise ProviderError("The embedding dimensions are inconsistent.")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM documents WHERE document_id = ?", (document.document_id,)
            ).fetchone()
            if row is not None:
                return IngestResponse(
                    document=DocumentInfo.model_validate(dict(row)), created=False
                )
            self._check_setting(connection, "embedding_dimension", str(dimension))
            connection.execute(
                "INSERT INTO documents VALUES (?, ?, ?, ?)",
                (
                    document.document_id,
                    document.title,
                    document.url,
                    document.chunk_count,
                ),
            )
            connection.executemany(
                "INSERT INTO chunks VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        chunk.chunk_id,
                        chunk.document_id,
                        chunk.section,
                        chunk.text,
                        vector.tobytes(),
                    )
                    for chunk, vector in zip(chunks, embeddings, strict=True)
                ],
            )
        return IngestResponse(document=document, created=True)

    def search(self, embedding: list[float], top_k: int) -> list[Chunk]:
        query = _normalise(embedding)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT chunk_id, document_id, title, url, section, text, embedding
                FROM chunks JOIN documents USING (document_id) ORDER BY chunk_id
                """
            ).fetchall()
        if not rows:
            return []
        vectors = np.stack(
            [np.frombuffer(row["embedding"], dtype="<f4") for row in rows]
        )
        if vectors.shape[1] != query.size:
            raise IndexMismatchError(
                "The query embedding dimension changed. Use a fresh DOCS_DB_PATH."
            )
        ranking = np.argsort(-(vectors @ query), kind="stable")[:top_k]
        return [
            Chunk(
                **{
                    key: rows[index][key]
                    for key in rows[index].keys()
                    if key != "embedding"
                }
            )
            for index in ranking
        ]

    def save_answer(self, question: str, response: QueryResponse) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO answers VALUES (?, ?, ?)",
                (str(response.answer_id), question, response.model_dump_json()),
            )

    def save_feedback(self, feedback: FeedbackRequest) -> FeedbackResponse | None:
        with self._connect() as connection:
            saved = connection.execute(
                """
                INSERT INTO feedback (answer_id, rating, comment)
                SELECT answer_id, ?, ? FROM answers WHERE answer_id = ?
                ON CONFLICT (answer_id) DO UPDATE
                SET rating = excluded.rating, comment = excluded.comment
                """,
                (feedback.rating, feedback.comment, str(feedback.answer_id)),
            ).rowcount
        return FeedbackResponse.model_validate(feedback.model_dump()) if saved else None


def _normalise(vector: list[float]) -> NDArray[np.float32]:
    values = np.asarray(vector, dtype=np.float64)
    length = np.linalg.norm(values)
    if values.ndim != 1 or not np.isfinite(length) or length <= 0:
        raise ProviderError("The embedding provider returned an invalid vector.")
    return np.asarray(values / length, dtype="<f4")
