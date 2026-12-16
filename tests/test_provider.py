import json

import httpx
import pytest
from openai import OpenAI

from docs_assistant.config import Settings
from docs_assistant.provider import OpenAIProvider, ProviderError
from docs_assistant.workflow import SearchQuery


def test_sdk_parses_structured_output_and_preserves_embedding_order() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path.endswith("/embeddings"):
            assert body["input"] == ["about uploads", "about errors"]
            return httpx.Response(
                200,
                json={
                    "object": "list",
                    "model": "text-embedding-3-small",
                    "usage": {"prompt_tokens": 4, "total_tokens": 4},
                    "data": [
                        {"object": "embedding", "index": 1, "embedding": [0.0, 1.0]},
                        {"object": "embedding", "index": 0, "embedding": [1.0, 0.0]},
                    ],
                },
            )
        assert request.url.path.endswith("/responses")
        assert body["store"] is False
        assert body["text"]["format"]["strict"] is True
        assert body["instructions"] == "Rewrite the question."
        assert json.loads(body["input"]) == {"question": "files?"}
        return httpx.Response(
            200,
            json={
                "id": "resp_fixture",
                "object": "response",
                "status": "completed",
                "output": [
                    {
                        "id": "message_fixture",
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [
                            {
                                "type": "output_text",
                                "text": '{"query":"FastAPI UploadFile"}',
                                "annotations": [],
                            }
                        ],
                    }
                ],
            },
        )

    provider = OpenAIProvider(Settings(openai_api_key=None))
    transport = httpx.MockTransport(respond)
    with OpenAI(
        api_key="test-placeholder", http_client=httpx.Client(transport=transport)
    ) as client:
        provider.client = client
        assert provider.embed(["about uploads", "about errors"]) == [
            [1.0, 0.0],
            [0.0, 1.0],
        ]
        result = provider.parse(
            "Rewrite the question.", {"question": "files?"}, SearchQuery
        )
        assert result.query == "FastAPI UploadFile"


def test_missing_api_key_has_an_actionable_service_error() -> None:
    provider = OpenAIProvider(Settings(openai_api_key=None))
    with pytest.raises(ProviderError, match="OPENAI_API_KEY") as error:
        provider.embed(["question"])
    assert error.value.status_code == 503
