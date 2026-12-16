import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from docs_assistant.models import Chunk, Document, DocumentInfo, IngestResponse, Passage
from docs_assistant.provider import ModelProvider
from docs_assistant.store import VectorStore

MAX_DOCUMENT_BYTES = 256 * 1024
MAX_CHUNKS = 512
CHUNK_CHARACTERS = 1600
OVERLAP_CHARACTERS = 200
EMBEDDING_BATCH_SIZE = 64
FILE_TYPES = {
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".html": "text/html",
    ".htm": "text/html",
}
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


class DocumentError(ValueError):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def load_upload(filename: str, content: bytes) -> Document:
    name = Path(filename.replace("\\", "/")).name
    media_type = FILE_TYPES.get(Path(name).suffix.lower())
    if media_type is None:
        raise DocumentError("Upload a Markdown, text or HTML file.", 415)
    return decode_document(content, media_type, name[:255])


def decode_document(
    content: bytes, media_type: str, title: str, url: str | None = None
) -> Document:
    if len(content) > MAX_DOCUMENT_BYTES:
        raise DocumentError("The document exceeds the 256 KiB limit.", 413)
    if media_type not in FILE_TYPES.values():
        raise DocumentError("The URL must serve Markdown, plain text or HTML.", 415)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise DocumentError("The document must be UTF-8 text.") from error
    if "\x00" in text:
        raise DocumentError("The document contains binary characters.")
    if media_type == "text/html":
        document = BeautifulSoup(text, "html.parser")
        for element in document.select(
            "script, style, nav, footer, aside, noscript, template, a.headerlink"
        ):
            element.decompose()
        main = (
            document.find("main")
            or document.find("article")
            or document.body
            or document
        )
        blocks = []
        for element in main.select("h1, h2, h3, h4, h5, h6, p, pre, li, tr"):
            if element.find_parent(["pre", "tr"]) or (
                element.name == "li" and element.find(["p", "li"])
            ):
                continue
            if element.name == "pre":
                code = element.get_text().strip("\n")
                fence_length = (
                    max((len(ticks) for ticks in re.findall(r"`+", code)), default=2)
                    + 1
                )
                fence = "`" * max(fence_length, 3)
                blocks.append(f"{fence}\n{code}\n{fence}")
            elif element.name.startswith("h"):
                blocks.append(
                    f"{'#' * int(element.name[1])} {element.get_text(' ', strip=True)}"
                )
            else:
                blocks.append(" ".join(element.stripped_strings))
        text = "\n\n".join(blocks) if blocks else main.get_text("\n", strip=True)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise DocumentError("The document does not contain readable text.")
    first_heading = None
    fence = ""
    for line in text.splitlines():
        heading = HEADING.match(line) if not fence else None
        if heading:
            first_heading = heading[2]
            break
        fence = _fence_after_line(line, fence)
    return Document((first_heading or title)[:255], text, url)


def split_document(document: Document) -> list[Passage]:
    headings: list[tuple[int, str]] = []
    lines: list[str] = []
    passages: list[Passage] = []
    fence = ""

    def flush_section() -> None:
        section = " > ".join(title for _, title in headings) or document.title
        body = "\n".join(lines).strip()
        if body:
            passages.extend(Passage(section, chunk) for chunk in _split_section(body))
        lines.clear()

    for line in document.text.splitlines():
        heading = HEADING.match(line) if not fence else None
        if heading:
            flush_section()
            level = len(heading[1])
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, heading[2][:140]))
            continue
        fence = _fence_after_line(line, fence)
        lines.append(line)
    flush_section()
    if not passages:
        return [Passage(document.title, document.text[:CHUNK_CHARACTERS])]
    return passages


def _split_section(body: str) -> list[str]:
    if len(body) <= CHUNK_CHARACTERS:
        return [body]

    # Avoid cuts inside fenced examples when a whole example fits in the chunk.
    boundaries = []
    offset = 0
    fence = ""
    for line in body.splitlines(keepends=True):
        previous_fence = fence
        fence = _fence_after_line(line, fence)
        if fence and not previous_fence:
            boundaries.append(offset)
        elif previous_fence and not fence:
            boundaries.append(offset + len(line))
        elif not fence and not line.strip():
            boundaries.append(offset + len(line))
        offset += len(line)

    chunks = []
    start = 0
    while start < len(body):
        limit = min(start + CHUNK_CHARACTERS, len(body))
        if limit == len(body):
            chunks.append(body[start:].strip())
            break
        minimum = start + OVERLAP_CHARACTERS
        end = max((point for point in boundaries if start < point <= limit), default=0)
        if not end:
            end = max(body.rfind("\n", minimum, limit), body.rfind(" ", minimum, limit))
            if end <= minimum:
                end = limit
        chunks.append(body[start:end].strip())
        # Reuse prose at a word boundary. A section boundary can end a complete code example.
        if end in boundaries:
            start = end
        else:
            start = max(start + 1, end - OVERLAP_CHARACTERS)
            next_space = body.find(" ", start, min(end, start + 40))
            if next_space >= 0:
                start = next_space + 1
    return [chunk for chunk in chunks if chunk]


def _fence_after_line(line: str, fence: str) -> str:
    marker = FENCE.match(line)
    if marker and not fence:
        return marker[1]
    if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
        return ""
    return fence


def ingest_document(
    document: Document, store: VectorStore, provider: ModelProvider
) -> IngestResponse:
    canonical = json.dumps(
        [document.title, document.url, document.text], ensure_ascii=False
    )
    document_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    existing = store.find_document(document_id)
    if existing is not None:
        return IngestResponse(document=existing, created=False)

    passages = split_document(document)
    if len(passages) > MAX_CHUNKS:
        raise DocumentError(
            "The document produces too many chunks. Split it into smaller files.", 413
        )
    info = DocumentInfo(
        document_id=document_id,
        title=document.title,
        url=document.url,
        chunk_count=len(passages),
    )
    chunks = [
        Chunk(
            document_id,
            f"{document_id}:{number:04}",
            document.title,
            document.url,
            part.section,
            part.text,
        )
        for number, part in enumerate(passages, start=1)
    ]
    inputs = [f"{chunk.title}\n{chunk.section}\n\n{chunk.text}" for chunk in chunks]
    vectors = []
    for start in range(0, len(inputs), EMBEDDING_BATCH_SIZE):
        vectors.extend(provider.embed(inputs[start : start + EMBEDDING_BATCH_SIZE]))
    return store.add_document(info, chunks, vectors)
