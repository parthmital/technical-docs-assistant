"""Index the bundled corpus using the same pipeline as POST /ingest."""

import json
from pathlib import Path

from docs_assistant.config import Settings
from docs_assistant.ingestion import DocumentError, decode_document, ingest_document
from docs_assistant.provider import DeepSeekProvider, ProviderError
from docs_assistant.store import IndexMismatchError, VectorStore

CORPUS = Path(__file__).resolve().parent.parent / "corpus"


def main() -> None:
    settings = Settings()
    provider = DeepSeekProvider(settings)
    try:
        store = VectorStore(settings.docs_db_path, settings.docs_embedding_model)
        sources = json.loads((CORPUS / "sources.json").read_text(encoding="utf-8"))
        for filename, url in sources.items():
            document = decode_document(
                (CORPUS / filename).read_bytes(), "text/markdown", filename, url
            )
            result = ingest_document(document, store, provider)
            action = "Indexed" if result.created else "Already indexed"
            print(
                f"{action} {result.document.title} ({result.document.chunk_count} chunks)."
            )
    except (DocumentError, IndexMismatchError, ProviderError) as error:
        raise SystemExit(str(error)) from error
    finally:
        provider.close()


if __name__ == "__main__":
    main()
