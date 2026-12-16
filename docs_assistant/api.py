import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, cast

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from docs_assistant.config import Settings
from docs_assistant.fetch import fetch_document
from docs_assistant.ingestion import (
    MAX_DOCUMENT_BYTES,
    DocumentError,
    ingest_document,
    load_upload,
)
from docs_assistant.models import (
    DocumentInfo,
    FeedbackRequest,
    FeedbackResponse,
    IngestResponse,
    QueryRequest,
    QueryResponse,
    UrlRequest,
)
from docs_assistant.provider import DeepSeekProvider, ModelProvider, ProviderError
from docs_assistant.store import IndexMismatchError, VectorStore
from docs_assistant.workflow import RagState, build_workflow

LOGGER = logging.getLogger(__name__)
MAX_REQUEST_BYTES = MAX_DOCUMENT_BYTES + 16 * 1024


class LimitRequestBody:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        received = 0

        async def receive_limited() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_REQUEST_BYTES:
                    raise HTTPException(
                        status_code=413, detail="The request body is too large."
                    )
            return message

        await self.app(scope, receive_limited, send)


class Assistant:
    def __init__(self, settings: Settings, provider: ModelProvider) -> None:
        self.store = VectorStore(settings.docs_db_path, settings.docs_embedding_model)
        self.provider = provider
        self.workflow = build_workflow(self.store, provider, settings)

    def ask(self, question: str) -> QueryResponse:
        state = cast(RagState, self.workflow.invoke({"question": question}))
        result = state["response"]
        self.store.save_answer(question, result)
        LOGGER.info(
            "query status=%s attempts=%d", result.status, result.retrieval_attempts
        )
        return result


def _get_assistant(request: Request) -> Assistant:
    assistant: Assistant = request.app.state.assistant
    return assistant


AppAssistant = Annotated[Assistant, Depends(_get_assistant)]


def create_app(
    settings: Settings | None = None, provider: ModelProvider | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        config = settings or Settings()
        owned_provider = DeepSeekProvider(config) if provider is None else None
        active_provider = provider or owned_provider
        assert active_provider is not None
        try:
            application.state.assistant = await run_in_threadpool(
                Assistant, config, active_provider
            )
            yield
        finally:
            if owned_provider is not None:
                await run_in_threadpool(owned_provider.close)

    application = FastAPI(
        title="Technical Documentation Assistant",
        description="Ask questions about indexed technical documentation and inspect the cited excerpts.",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(LimitRequestBody)

    @application.exception_handler(ProviderError)
    @application.exception_handler(DocumentError)
    async def handle_service_error(
        _: Request, error: ProviderError | DocumentError
    ) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=error.status_code)

    @application.exception_handler(IndexMismatchError)
    async def handle_index_error(_: Request, error: IndexMismatchError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=503)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/query")
    def query(body: QueryRequest, assistant: AppAssistant) -> QueryResponse:
        return assistant.ask(body.question)

    @application.get("/documents")
    def list_documents(assistant: AppAssistant) -> list[DocumentInfo]:
        return assistant.store.list_documents()

    @application.post(
        "/ingest",
        status_code=201,
        responses={200: {"model": IngestResponse, "description": "Already indexed."}},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {"schema": UrlRequest.model_json_schema()},
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "required": ["file"],
                            "properties": {
                                "file": {"type": "string", "format": "binary"}
                            },
                            "additionalProperties": False,
                        }
                    },
                },
            }
        },
    )
    async def ingest(
        request: Request, response: Response, assistant: AppAssistant
    ) -> IngestResponse:
        media_type = (
            request.headers.get("content-type", "").split(";", 1)[0].lower().strip()
        )
        if media_type == "application/json":
            try:
                body = UrlRequest.model_validate_json(await request.body())
            except ValidationError as error:
                raise HTTPException(
                    status_code=422, detail="Provide a single URL in the JSON body."
                ) from error
            document = await run_in_threadpool(fetch_document, body.url)
        elif media_type == "multipart/form-data":
            async with request.form(max_files=1, max_fields=0) as form:
                upload = form.get("file")
                if not isinstance(upload, UploadFile) or not upload.filename:
                    raise HTTPException(
                        status_code=422, detail="Provide a single file field."
                    )
                content = await upload.read(MAX_DOCUMENT_BYTES + 1)
                document = await run_in_threadpool(
                    load_upload, upload.filename, content
                )
        else:
            raise HTTPException(
                status_code=415,
                detail="Use JSON for a URL or multipart form data for a file.",
            )
        result = await run_in_threadpool(
            ingest_document, document, assistant.store, assistant.provider
        )
        if not result.created:
            response.status_code = 200
        return result

    @application.post("/feedback")
    def submit_feedback(
        body: FeedbackRequest, assistant: AppAssistant
    ) -> FeedbackResponse:
        result = assistant.store.save_feedback(body)
        if result is None:
            raise HTTPException(status_code=404, detail="The answer ID was not found.")
        return result

    return application


app = create_app()
