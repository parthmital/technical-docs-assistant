import json
from typing import Any, Protocol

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


class OpenAIProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        api_key = (
            settings.openai_api_key.get_secret_value()
            if settings.openai_api_key
            else ""
        )
        self.client = (
            OpenAI(api_key=api_key, timeout=25, max_retries=0) if api_key else None
        )

    def close(self) -> None:
        if self.client is not None:
            self.client.close()

    def _require_client(self) -> OpenAI:
        if self.client is None:
            raise ProviderError("Set OPENAI_API_KEY to enable model calls.", 503)
        return self.client

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self._require_client().embeddings.create(
                model=self.settings.docs_embedding_model,
                input=texts,
                encoding_format="float",
            )
        except APIError as error:
            raise _provider_error(error) from error
        ordered = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in ordered] != list(range(len(texts))):
            raise ProviderError("The embedding provider returned an incomplete batch.")
        return [item.embedding for item in ordered]

    def parse[Result: BaseModel](
        self, instructions: str, payload: dict[str, Any], schema: type[Result]
    ) -> Result:
        try:
            response = self._require_client().responses.parse(
                model=self.settings.docs_chat_model,
                instructions=instructions,
                input=json.dumps(payload, ensure_ascii=False),
                text_format=schema,
                max_output_tokens=1800,
                store=False,
            )
        except APIError as error:
            raise _provider_error(error) from error
        except (ValidationError, ValueError) as error:
            raise ProviderError(
                "The model returned an invalid structured response."
            ) from error
        if response.status != "completed" or response.output_parsed is None:
            raise ProviderError(
                "The model did not return a completed structured response."
            )
        return response.output_parsed


def _provider_error(error: APIError) -> ProviderError:
    if isinstance(error, APIConnectionError):
        return ProviderError("The model provider is temporarily unreachable.", 503)
    if isinstance(error, APIStatusError) and error.status_code in {401, 403, 429}:
        return ProviderError(
            "The model provider rejected the credentials or quota.", 503
        )
    return ProviderError("The model provider could not complete the request.")
