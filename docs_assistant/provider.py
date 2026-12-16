import json
from threading import Lock
from typing import Any, Protocol

from fastembed import TextEmbedding
from openai import APIConnectionError, APIError, APIStatusError, OpenAI
from pydantic import BaseModel, ValidationError

from docs_assistant.config import Settings


class ProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class ModelProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def parse[Result: BaseModel](
        self, instructions: str, payload: dict[str, Any], schema: type[Result]
    ) -> Result: ...


class DeepSeekProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._encoder: TextEmbedding | None = None
        self._encoder_lock = Lock()
        api_key = (
            settings.deepseek_api_key.get_secret_value()
            if settings.deepseek_api_key
            else ""
        )
        self.client = (
            OpenAI(
                api_key=api_key,
                base_url="https://api.deepseek.com",
                timeout=30,
                max_retries=0,
            )
            if api_key
            else None
        )

    def close(self) -> None:
        if self.client is not None:
            self.client.close()

    def _require_client(self) -> OpenAI:
        if self.client is None:
            raise ProviderError("Set DEEPSEEK_API_KEY to enable chat calls.", 503)
        return self.client

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            with self._encoder_lock:
                if self._encoder is None:
                    self._encoder = TextEmbedding(
                        model_name=self.settings.docs_embedding_model,
                        cache_dir=".cache/fastembed",
                        threads=2,
                    )
                encoder = self._encoder
            return [vector.tolist() for vector in encoder.embed(texts)]
        except Exception as error:
            raise ProviderError(
                "The local embedding model failed. Check DOCS_EMBEDDING_MODEL and the model cache.",
                503,
            ) from error

    def parse[Result: BaseModel](
        self, instructions: str, payload: dict[str, Any], schema: type[Result]
    ) -> Result:
        client = self._require_client()
        output_schema = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        data = json.dumps(payload, ensure_ascii=False)
        for _ in range(2):
            try:
                response = client.chat.completions.create(
                    model=self.settings.docs_chat_model,
                    messages=[
                        {
                            "role": "system",
                            "content": f"{instructions}\nReturn one JSON object matching this schema: {output_schema}",
                        },
                        {"role": "user", "content": data},
                    ],
                    response_format={"type": "json_object"},
                    extra_body={"thinking": {"type": "disabled"}},
                    max_tokens=1800,
                    temperature=0,
                )
            except APIError as error:
                raise _provider_error(error) from error
            choice = response.choices[0] if response.choices else None
            if choice is None or choice.finish_reason != "stop":
                break
            if choice.message.content and choice.message.content.strip():
                try:
                    return schema.model_validate_json(
                        choice.message.content, strict=True
                    )
                except ValidationError as error:
                    raise ProviderError(
                        "The model returned an invalid structured response."
                    ) from error
        raise ProviderError("The model did not return a completed structured response.")


def _provider_error(error: APIError) -> ProviderError:
    if isinstance(error, APIConnectionError):
        return ProviderError("The model provider is temporarily unreachable.", 503)
    if isinstance(error, APIStatusError) and error.status_code == 402:
        return ProviderError("The DeepSeek account has insufficient API balance.", 503)
    if isinstance(error, APIStatusError) and error.status_code in {401, 403, 429}:
        return ProviderError(
            "The model provider rejected the credentials or quota.", 503
        )
    return ProviderError("The model provider could not complete the request.")
