# Security

Purpose: Which boundaries are controlled, and what risks remain? Read when: Changing request handling, ingestion, model calls or deployment.
Last verified: 2026-12-17.

## Threat Model

- **Assets.** `DEEPSEEK_API_KEY`, the local SQLite database (saved questions, answers, feedback and indexed chunks), and the host network boundary during URL ingestion.
- **Entry points and trust boundaries:** HTTP endpoints (`/query`, `/ingest`, `/feedback`, `/documents`, `/health`), uploaded files, remote HTTPS documentation servers, DeepSeek API responses, and SQLite storage.
- **Main threats:** SSRF against internal or non-public network addresses via `/ingest` URLs, oversized payloads or chunk bombs, prompt injection inside indexed passages, leakage of API keys or upstream error bodies, and SQL injection or orphaned feedback records.

## Controls

| Boundary | Control and Location |
| --- | --- |
| API to uploads | `LimitRequestBody` caps requests at 272 KiB (`docs_assistant/api.py`). `request.form(max_files=1, max_fields=0)` allows one `file` field. `decode_document` and `ingest_document` cap documents at 256 KiB and 512 chunks, accept UTF-8 `.md`, `.txt`, `.html` or `.htm`, reject null bytes, and strip active HTML tags (`docs_assistant/ingestion.py`). |
| API to remote URL | `fetch_document` requires public HTTPS on port 443, rejects credentials and redirects, verifies that all resolved addresses pass its public-IP check, and pins the socket to a validated address with TLS hostname verification. It requires `Content-Encoding: identity`, caps the document at 256 KiB, and checks a 10-second deadline around network reads with connect and read timeouts of up to 4 seconds. DNS resolution uses the system resolver (`docs_assistant/fetch.py`). |
| Content to the model | `DATA_BOUNDARY` instructs models to treat JSON payloads as data. Models have no tool or database access. `grade` filters passages, and `verify_grounding` checks `evidence_ids` and claim entailment before returning an answer (`docs_assistant/workflow.py`). |
| API to the database | All queries use parameterised SQLite statements with `PRAGMA foreign_keys = ON` and `CHECK (rating IN ('up', 'down'))` (`docs_assistant/store.py`). Request models forbid extra fields (`docs_assistant/models.py`). |
| Credentials and errors | `Settings` reads `DEEPSEEK_API_KEY` as `SecretStr` (`docs_assistant/config.py`). `_provider_error` returns short messages without upstream response bodies (`docs_assistant/provider.py`). |

### Verification Scope

Automated tests in `tests/test_api.py`, `tests/test_ingestion.py` and `tests/test_provider.py` exercise accepted and rejected request bodies, public URL source handling, blocked non-public DNS answers, provider error mapping, and invalid or unsupported citations using controlled model outputs.

The submission review also checked the Git index and branch history for the local credential and common credential patterns. The published evaluation files contain requests and responses from the bundled public corpus and a synthetic feedback comment. The confidential brief, `.env`, databases and local verification files are ignored.

## Residual Risks and Required Actions

- **No authentication or rate limiting.** The default launch command binds to `127.0.0.1` for a single trusted local user. Add authentication, rate limiting and TLS termination before exposing the API beyond localhost.
- **External data transfer.** FastEmbed computes vectors locally, while query analysis, grading, generation and verification send the question and relevant excerpts or drafts to DeepSeek. Review [DeepSeek platform terms](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html) before indexing confidential material.
- **Unencrypted local store.** SQLite stores questions, answers and feedback in plaintext without application-layer encryption. Restrict filesystem permissions on `DOCS_DB_PATH` and its backups.
- **Prompt injection and Markdown output.** Prompt separation, structured output and verification reduce prompt-injection risk, but a malicious document can still influence model judgement. Sanitise returned Markdown before rendering it in a browser UI ([OWASP GenAI risks](https://genai.owasp.org/llm-top-10/)).
