from pathlib import Path

import pytest

from docs_assistant.ingestion import CHUNK_CHARACTERS, decode_document, split_document
from docs_assistant.models import Document
from docs_assistant.store import IndexMismatchError, VectorStore


def test_split_preserves_heading_paths_and_fenced_examples() -> None:
    prose = "Read an upload in bounded pieces. " * 25
    sample = "```python\n# This line belongs to the code.\nawait upload.read(16)\n```"
    text = f"# Uploads\n\n## Reading\n\n{prose}\n\n{sample}\n\n{prose}\n\n## Closing\n\nClose the file."
    passages = split_document(Document("Uploads", text))
    assert all(len(passage.text) <= CHUNK_CHARACTERS for passage in passages)
    code_passages = [
        passage for passage in passages if "await upload.read(16)" in passage.text
    ]
    assert code_passages[0].section == "Uploads > Reading"
    assert sample in code_passages[0].text
    assert passages[-1].section == "Uploads > Closing"
    assert passages[-1].text == "Close the file."


def test_split_bounds_long_unbroken_text_without_losing_content() -> None:
    text = "x" * (CHUNK_CHARACTERS * 3 + 1) + "end"
    passages = split_document(Document("Long lines", text))
    assert len(passages) > 3
    assert all(0 < len(passage.text) <= CHUNK_CHARACTERS for passage in passages)
    assert passages[-1].text.endswith("end")
    assert sum(len(passage.text) for passage in passages) > len(text)


def test_long_fenced_example_survives_a_short_prose_prefix() -> None:
    code = "```python\n" + "print('Example line.')\n" * 66 + "```"
    text = f"## Example\n\n{'A short introduction. ' * 7}\n\n{code}"
    passages = split_document(Document("Guide", text))
    assert passages[-1].text == code


def test_a_code_comment_is_not_used_as_a_document_title() -> None:
    content = b"```python\n# Example only\n```\n\n# Actual title\n\nThis is the documentation."
    document = decode_document(content, "text/markdown", "guide.md")
    assert document.title == "Actual title"


def test_html_uses_document_content_and_drops_scripts_and_navigation() -> None:
    content = b"""
        <html><nav><p>Page navigation</p></nav><main>
        <h1>Upload guide<a class="headerlink" href="#upload-guide">#</a></h1>
        <h2>Reading</h2><p>Read a bounded prefix.</p>
        <pre><code>await file.read(16)</code></pre><script>ignored()</script>
        </main></html>
    """
    document = decode_document(content, "text/html", "fallback", "https://example.org")
    assert document.title == "Upload guide"
    assert document.url == "https://example.org"
    assert "Page navigation" not in document.text
    assert "ignored()" not in document.text
    assert "```\nawait file.read(16)\n```" in document.text
    assert split_document(document)[0].section == "Upload guide > Reading"


def test_index_rejects_embedding_model_changes_on_restart(tmp_path: Path) -> None:
    path = tmp_path / "index.sqlite3"
    VectorStore(path, "first-embedding-model")
    with pytest.raises(IndexMismatchError, match="embedding_model"):
        VectorStore(path, "second-embedding-model")
