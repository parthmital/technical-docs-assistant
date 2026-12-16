import ipaddress
import re
import socket
from time import monotonic
from urllib.parse import quote, urlsplit, urlunsplit

from urllib3 import HTTPSConnectionPool, Timeout
from urllib3.exceptions import HTTPError

from docs_assistant.ingestion import MAX_DOCUMENT_BYTES, DocumentError, decode_document
from docs_assistant.models import Document

FETCH_TIMEOUT_SECONDS = 10
HOSTNAME = re.compile(r"[a-zA-Z0-9.-]+\Z")


def fetch_document(url: str) -> Document:
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").encode("idna").decode("ascii").rstrip(".")
        port = parsed.port
    except (ValueError, UnicodeError) as error:
        raise DocumentError("Enter a valid public HTTPS URL.") from error
    if (
        parsed.scheme != "https"
        or not HOSTNAME.fullmatch(hostname)
        or port not in {None, 443}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path.startswith("//")
        or any(
            character.isspace() or ord(character) < 32 or character == "\\"
            for character in url
        )
    ):
        raise DocumentError("Use a public HTTPS URL on port 443 without credentials.")

    deadline = monotonic() + FETCH_TIMEOUT_SECONDS
    try:
        addresses = {
            str(entry[4][0])
            for entry in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        }
    except OSError as error:
        raise DocumentError("The document host could not be resolved.", 502) from error
    if not addresses or any(not _is_public(address) for address in addresses):
        raise DocumentError("The document host must resolve to public addresses only.")

    path = quote(parsed.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(parsed.query, safe="/%?:@!$&'()*+,;=-._~")
    target = urlunsplit(("", "", path, query, ""))
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise DocumentError("Fetching the document timed out.", 504)
    # Connect to a validated address while verifying the certificate for the original hostname.
    address = sorted(addresses, key=lambda candidate: (":" in candidate, candidate))[0]
    with HTTPSConnectionPool(
        address,
        port=443,
        server_hostname=hostname,
        assert_hostname=hostname,
        cert_reqs="CERT_REQUIRED",
        timeout=Timeout(
            total=remaining, connect=min(4, remaining), read=min(4, remaining)
        ),
    ) as pool:
        try:
            with pool.urlopen(
                "GET",
                target,
                headers={"Host": hostname, "Accept-Encoding": "identity"},
                assert_same_host=False,
                redirect=False,
                retries=False,
                preload_content=False,
                decode_content=False,
            ) as response:
                if 300 <= response.status < 400:
                    raise DocumentError(
                        "Use the final document URL. Redirects are disabled."
                    )
                if response.status != 200:
                    raise DocumentError(
                        "The document server did not return a successful response.", 502
                    )
                if (
                    response.headers.get("Content-Encoding", "identity").lower()
                    != "identity"
                ):
                    raise DocumentError(
                        "The document server must provide an uncompressed response.",
                        415,
                    )
                media_type = (
                    response.headers.get("Content-Type", "")
                    .split(";", 1)[0]
                    .strip()
                    .lower()
                )
                content = bytearray()
                while block := response.read1(
                    min(16384, MAX_DOCUMENT_BYTES + 1 - len(content))
                ):
                    content.extend(block)
                    if len(content) > MAX_DOCUMENT_BYTES:
                        raise DocumentError(
                            "The document exceeds the 256 KiB limit.", 413
                        )
                    if monotonic() >= deadline:
                        raise DocumentError("Fetching the document timed out.", 504)
        except HTTPError as error:
            raise DocumentError(
                "The document server could not be reached over HTTPS.", 502
            ) from error
    source = urlunsplit(("https", hostname, path, query, ""))
    return decode_document(bytes(content), media_type, hostname + path, source)


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not (ip.is_multicast or ip.is_reserved)
