# Security

Purpose: Which boundaries are controlled, and what risks remain? Read when: Changing request handling, ingestion, model calls or deployment.
Last verified: 2026-12-16.

## Threat Model and Controls

| Boundary | Control |
| --- | --- |
| API to uploads | Bound total request and document size. Accept one UTF-8 text, Markdown or HTML file. Uploaded filenames are used as display data. |
| API to remote URL | Require public HTTPS on port 443. Reject credentials, non-public addresses and redirects. Connect to the validated address and verify the certificate for the original hostname. Bound response size and network reads. |
| Uploaded content to the model | Treat passages as untrusted material. The model has no tools or database access. Filter the context, validate citation IDs, and check claim support before disclosure. |
| API to the database | Bind all user data as SQL parameters. Enforce valid feedback values and an existing parent answer. |
| Model credentials and errors | Read keys from the environment or local `.env`. Return short provider errors without upstream response bodies. |

## Residual Risks

- The default launch command binds to `127.0.0.1`. The service has no authentication, rate limiting or tenant boundaries. Treat it as a trusted local application.
- FastEmbed computes vectors locally. Query analysis, grading, generation and verification send the question and relevant request data, including retrieved passages or drafts, to DeepSeek. Review DeepSeek's terms and privacy information before using confidential material. [DeepSeek platform terms](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html).
- SQLite stores questions, answers and feedback locally without an application encryption layer. Apply appropriate filesystem controls to the database and its backups.
- Prompt separation, structured output and the verifier reduce some risks. A malicious document can still influence judgement. Treat returned Markdown as untrusted if adding a renderer. [OWASP GenAI risks](https://genai.owasp.org/llm-top-10/).

## Verification Scope

Automated tests exercise accepted and rejected request bodies, public URL source handling, blocked non-public DNS answers, provider error mapping, and invalid or unsupported citations. The tests use controlled model outputs. They establish routing and boundary behaviour independently of model quality.
