import socket
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import BaseModel

from docs_assistant import api, fetch
from docs_assistant.api import create_app
from docs_assistant.config import Settings
from docs_assistant.ingestion import MAX_DOCUMENT_BYTES
from docs_assistant.models import Document
from docs_assistant.provider import ProviderError
from docs_assistant.workflow import Claim, Draft, Grades, GroundingVerdict, SearchQuery

QUESTION = "How do I stop a request with 404?"
RELEVANT = "# Errors\n\n## Missing items\n\nRaise HTTPException with status_code=404."
DISTRACTOR = "# Uploads\n\nUse multipart form data for file uploads."


class ScriptedProvider:
    def __init__(self) -> None:
        self.outputs: list[tuple[type[BaseModel], dict[str, Any]]] = []
        self.calls: list[tuple[type[BaseModel], dict[str, Any]]] = []
        self.embedding_inputs: list[str] = []
        self.is_unavailable = False

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self.is_unavailable:
            raise ProviderError("The model provider is temporarily unreachable.", 503)
        self.embedding_inputs.extend(texts)
        return [
            [0.0, 1.0] if "multipart" in text.lower() else [1.0, 0.0] for text in texts
        ]

    def parse[Result: BaseModel](
        self, instructions: str, payload: dict[str, Any], schema: type[Result]
    ) -> Result:
        self.calls.append((schema, payload))
        expected, output = self.outputs.pop(0)
        assert expected is schema
        return schema.model_validate(output)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        docs_db_path=tmp_path / "assistant.sqlite3", docs_top_k=2, docs_max_retries=2
    )


def upload(
    client: TestClient, content: str = RELEVANT, name: str = "guide.md"
) -> Response:
    return client.post(
        "/ingest", files={"file": (name, content.encode(), "text/plain")}
    )


def grades(*values: bool) -> tuple[type[BaseModel], dict[str, Any]]:
    return Grades, {
        "grades": [
            {"id": number, "relevant": value} for number, value in enumerate(values, 1)
        ]
    }


def scripted_answer() -> dict[str, Any]:
    return Draft(
        claims=[Claim(text="Raise `HTTPException(status_code=404)`.", evidence_ids=[1])]
    ).model_dump()


def test_rewrite_filters_irrelevant_chunks_and_persists_feedback(
    settings: Settings,
) -> None:
    provider = ScriptedProvider()
    provider.outputs = [
        (SearchQuery, {"query": "multipart"}),
        grades(False, False),
        (SearchQuery, {"query": "HTTPException status_code 404"}),
        grades(True, False),
        (Draft, scripted_answer()),
        (GroundingVerdict, {"supported": True}),
    ]
    with TestClient(create_app(settings, provider)) as client:
        assert upload(client, RELEVANT).status_code == 201
        assert upload(client, DISTRACTOR).status_code == 201
        response = client.post("/query", json={"question": QUESTION})
        assert response.status_code == 200
        answer = response.json()
        assert answer["status"] == "answered"
        assert answer["retrieval_attempts"] == 2
        assert answer["answer"] == "Raise `HTTPException(status_code=404)`.\n\n[1]"
        assert len(answer["sources"]) == 1
        assert answer["sources"][0]["section"] == "Errors > Missing items"
        assert (
            answer["sources"][0]["excerpt"]
            == "Raise HTTPException with status_code=404."
        )
        second_grade = provider.calls[3][1]
        assert [excerpt["title"] for excerpt in second_grade["excerpts"]] == [
            "Errors",
            "Uploads",
        ]
        generation = provider.calls[4][1]
        assert [excerpt["title"] for excerpt in generation["excerpts"]] == ["Errors"]
        assert provider.embedding_inputs[-2:] == [
            "multipart",
            "HTTPException status_code 404",
        ]

    with TestClient(create_app(settings, ScriptedProvider())) as restarted:
        assert len(restarted.get("/documents").json()) == 2
        recorded = restarted.post(
            "/feedback", json={"answer_id": answer["answer_id"], "rating": "up"}
        )
        assert recorded.status_code == 200
        updated = restarted.post(
            "/feedback",
            json={
                "answer_id": answer["answer_id"],
                "rating": "down",
                "comment": "Needs code.",
            },
        )
        assert updated.json() == {
            "answer_id": answer["answer_id"],
            "rating": "down",
            "comment": "Needs code.",
        }
        unknown = restarted.post(
            "/feedback", json={"answer_id": str(uuid4()), "rating": "up"}
        )
        assert unknown.status_code == 404


def test_retry_budget_ends_with_abstention(settings: Settings) -> None:
    provider = ScriptedProvider()
    provider.outputs = [
        (SearchQuery, {"query": "lunar orbit"}),
        grades(False),
        (SearchQuery, {"query": "moon time around earth"}),
        grades(False),
        (SearchQuery, {"query": "sidereal month orbital period"}),
        grades(False),
    ]
    with TestClient(create_app(settings, provider)) as client:
        assert upload(client).status_code == 201
        response = client.post(
            "/query", json={"question": "What is the Moon's orbital period?"}
        )
    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_evidence"
    assert response.json()["retrieval_attempts"] == 3
    assert response.json()["sources"] == []
    assert not provider.outputs


def test_duplicate_rewrite_ends_without_repeating_vector_search(
    settings: Settings,
) -> None:
    provider = ScriptedProvider()
    provider.outputs = [
        (SearchQuery, {"query": QUESTION}),
        grades(False),
        (SearchQuery, {"query": QUESTION.upper()}),
    ]
    with TestClient(create_app(settings, provider)) as client:
        assert upload(client).status_code == 201
        response = client.post("/query", json={"question": QUESTION})
    assert response.json()["retrieval_attempts"] == 1
    assert response.json()["status"] == "insufficient_evidence"


@pytest.mark.parametrize("evidence_id", [1, 99])
def test_unsupported_or_invented_citations_never_reach_the_answer(
    settings: Settings, evidence_id: int
) -> None:
    provider = ScriptedProvider()
    provider.outputs = [
        (SearchQuery, {"query": "HTTPException"}),
        grades(True),
        (
            Draft,
            {
                "claims": [
                    {"text": "Use exit_request(404).", "evidence_ids": [evidence_id]}
                ]
            },
        ),
    ]
    if evidence_id == 1:
        provider.outputs.append((GroundingVerdict, {"supported": False}))
    with TestClient(create_app(settings, provider)) as client:
        assert upload(client).status_code == 201
        response = client.post("/query", json={"question": QUESTION})
    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_evidence"
    assert response.json()["sources"] == []
    assert "exit_request" not in response.json()["answer"]
    assert not provider.outputs


def test_incomplete_grading_is_an_upstream_error(settings: Settings) -> None:
    provider = ScriptedProvider()
    provider.outputs = [(SearchQuery, {"query": "HTTPException"}), grades()]
    with TestClient(create_app(settings, provider)) as client:
        assert upload(client).status_code == 201
        response = client.post("/query", json={"question": QUESTION})
    assert response.status_code == 502


def test_empty_index_and_invalid_requests_do_not_use_the_provider(
    settings: Settings,
) -> None:
    provider = ScriptedProvider()
    with TestClient(create_app(settings, provider)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/documents").json() == []
        response = client.post("/query", json={"question": QUESTION})
        assert response.json()["status"] == "insufficient_evidence"
        assert response.json()["retrieval_attempts"] == 0
        assert client.post("/query", json={"question": "   "}).status_code == 422
        assert client.post("/query", json={"question": "a" * 2001}).status_code == 422
        assert client.post("/ingest", json={"urls": []}).status_code == 422
        assert client.post("/ingest", content="payload").status_code == 415
        assert upload(client, name="bad.pdf").status_code == 415
        assert upload(client, content=" ").status_code == 422
        assert upload(client, content="a" * (MAX_DOCUMENT_BYTES + 1)).status_code == 413
        assert (
            upload(client, content="a" * (MAX_DOCUMENT_BYTES + 32_000)).status_code
            == 413
        )
    assert not provider.calls and not provider.embedding_inputs


def test_duplicate_ingestion_is_idempotent_and_failed_embedding_is_atomic(
    settings: Settings,
) -> None:
    provider = ScriptedProvider()
    with TestClient(create_app(settings, provider)) as client:
        provider.is_unavailable = True
        assert upload(client).status_code == 503
        assert client.get("/documents").json() == []
        provider.is_unavailable = False
        first, duplicate = upload(client), upload(client)
        assert first.status_code == 201 and duplicate.status_code == 200
        assert first.json()["document"] == duplicate.json()["document"]
        assert duplicate.json()["created"] is False
        assert len(provider.embedding_inputs) == 1


def test_url_ingestion_retains_source_url(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://example.com/tutorial"

    def fetch_fixture(source: str) -> Document:
        return Document("Errors", RELEVANT, source)

    monkeypatch.setattr(api, "fetch_document", fetch_fixture)
    with TestClient(create_app(settings, ScriptedProvider())) as client:
        response = client.post("/ingest", json={"url": url})
        assert response.status_code == 201
        assert response.json()["document"]["url"] == url
        assert client.get("/documents").json()[0]["url"] == url


def test_url_with_a_nonpublic_dns_answer_is_denied_before_connection(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def resolve(*args: Any, **kwargs: Any) -> list[tuple[Any, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", 443))]

    def fail_if_connected(*args: Any, **kwargs: Any) -> None:
        pytest.fail("A rejected host must never reach the connection pool.")

    monkeypatch.setattr(fetch.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(fetch, "HTTPSConnectionPool", fail_if_connected)
    with TestClient(create_app(settings, ScriptedProvider())) as client:
        response = client.post(
            "/ingest", json={"url": "https://docs.example.com/reference"}
        )
    assert response.status_code == 422
    assert "public addresses" in response.json()["detail"]
