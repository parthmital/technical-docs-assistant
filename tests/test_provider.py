import json
from pathlib import Path

import httpx
import pytest
from openai import OpenAI
from pydantic import SecretStr

from docs_assistant.config import Settings
from docs_assistant.provider import DeepSeekProvider, ProviderError
from docs_assistant.workflow import SearchQuery


def test_reads_deepseek_key_from_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    dotenv = tmp_path / ".env"
    dotenv.write_text("DEEPSEEK_API_KEY=test-placeholder\n", encoding="utf-8")
    provider = DeepSeekProvider(Settings(_env_file=dotenv))
    try:
        assert provider.client is not None
        assert provider.client.api_key == "test-placeholder"
        assert provider.client.base_url.host == "api.deepseek.com"
    finally:
        provider.close()


@pytest.mark.parametrize("first_content", [" ", '{"query":123}'])
def test_deepseek_json_retries_blank_but_rejects_a_schema_violation(
    first_content: str,
) -> None:
    requests = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        body = json.loads(request.content)
        assert request.url.path == "/chat/completions"
        assert body["model"] == "deepseek-flash"
        assert body["response_format"] == {"type": "json_object"}
        assert body["thinking"] == {"type": "disabled"}
        system, user = body["messages"]
        assert system["role"] == "system"
        assert "Rewrite the question." in system["content"]
        assert json.loads(user["content"]) == {"question": "files?"}
        return httpx.Response(
            200,
            json={
                "id": "completion_fixture",
                "object": "chat.completion",
                "model": "deepseek-flash",
                "created": 0,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": first_content
                            if requests == 1
                            else '{"query":"FastAPI UploadFile"}',
                        },
                    }
                ],
            },
        )

    provider = DeepSeekProvider(
        Settings(
            _env_file=None, deepseek_api_key=None, docs_chat_model="deepseek-flash"
        )
    )
    with OpenAI(
        api_key="test-placeholder",
        base_url="https://api.deepseek.com",
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    ) as client:
        provider.client = client
        if not first_content.strip():
            result = provider.parse(
                "Rewrite the question.", {"question": "files?"}, SearchQuery
            )
            assert result.query == "FastAPI UploadFile"
            assert requests == 2
        else:
            with pytest.raises(ProviderError, match="invalid structured response"):
                provider.parse(
                    "Rewrite the question.", {"question": "files?"}, SearchQuery
                )
            assert requests == 1


def test_missing_api_key_has_an_actionable_service_error() -> None:
    provider = DeepSeekProvider(Settings(deepseek_api_key=SecretStr("")))
    with pytest.raises(ProviderError, match="DEEPSEEK_API_KEY") as error:
        provider.parse("Rewrite the question.", {"question": "files?"}, SearchQuery)
    assert error.value.status_code == 503
