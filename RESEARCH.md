# Research

Purpose: What evidence informed the design? Read when: Revisiting the workflow, provider or store.
Last verified: 2026-12-16.

## LangGraph and Model Calls (2026-12-16)

- **Brief:** Select an orchestration pattern and structured chat provider boundary for corrective retrieval-augmented generation with strict abstention.
- **Scope:** Reviewed official LangGraph documentation, RAG tutorials and DeepSeek JSON Output documentation on 2026-12-16.
- **Findings:** LangGraph's Graph API supports typed state (`RagState`) and conditional edges for bounded retrieve-grade-rewrite loops. Broader CRAG and Self-RAG patterns include web search fallback, which would break single-corpus traceability. DeepSeek's OpenAI-compatible Chat Completions API supports JSON Output, which Pydantic can validate strictly while graph checks verify grading coverage and citation IDs.
- **Decision:** Adopt LangGraph for typed stateful routing, keep fallback rewrites inside the indexed corpus so every claim stays traceable to an ingested source, and adapt DeepSeek JSON Output with a single blank-content retry plus application-level schema and grounding checks.
- **Sources:** Official docs ([LangGraph agentic RAG](https://docs.langchain.com/oss/python/langgraph/agentic-rag), [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [DeepSeek API quick start](https://api-docs.deepseek.com/), [DeepSeek JSON Output](https://api-docs.deepseek.com/guides/json_mode/)). Reference implementations ([CRAG notebook](https://github.com/langchain-ai/langgraph/blob/main/examples/rag/langgraph_crag.ipynb), [Self-reflective RAG](https://www.langchain.com/blog/agentic-rag-with-langgraph), [LangChain Open Tutorial](https://langchain-opentutorial.gitbook.io/langchain-opentutorial/17-langgraph/02-structures/06-langgraph-agentic-rag), [FutureSmart AI tutorial](https://blog.futuresmart.ai/langgraph-rag-agent-tutorial-basics-to-advanced-multi-agent-ai-chatbot)).

## Vector Storage (2026-12-16)

- **Brief:** Choose a local embedding runtime and vector store for a small technical documentation corpus without requiring a second hosted API key.
- **Scope:** Compared local vector index options and CPU embedding libraries against a four-guide corpus on 2026-12-16.
- **Findings:** Chroma's persistent client provides a maintained vector index when scale demands approximate search, whereas SQLite plus NumPy keeps vectors, metadata, answers and feedback in one transactional file. FastEmbed `0.9.1` runs quantised `BAAI/bge-small-en-v1.5` locally on CPU via ONNX runtime after an initial model download, avoiding hosted embedding credentials and network latency per chunk.
- **Decision:** Build exact cosine search over normalised float32 vectors in SQLite and NumPy for simplicity and single-store atomicity, and adopt FastEmbed `0.9.1` for local CPU embeddings. Revisit with an approximate vector index when corpus scan latency grows.
- **Sources:** Official docs ([Chroma clients](https://cookbook.chromadb.dev/core/clients/), [FastEmbed model registry](https://qdrant.tech/documentation/embeddings/fastembed/), [FastEmbed CPU guide](https://qdrant.tech/documentation/tutorials-basics/generate-embeddings-fastembed/)).

## Corpus and Ingestion (2026-12-16)

- **Brief:** Define the bundled FastAPI reference corpus and safe file/URL ingestion boundaries.
- **Scope:** Reviewed FastAPI upload/file guides, OWASP SSRF prevention guidance and urllib3 custom SNI usage on 2026-12-16.
- **Findings:** The four bundled guides cover file uploads, yield dependencies, error handling and response models, mapped to canonical URLs in [sources.json](corpus/sources.json). Defensive URL fetching requires resolving DNS first, rejecting non-public addresses and redirects, pinning the connection to a validated IP and verifying TLS against the original hostname.
- **Decision:** Adopt multipart form uploads (`file`) alongside validated public-HTTPS URL ingestion (`fetch_document`) using IP pinning with custom SNI hostname verification.
- **Sources:** Official docs ([FastAPI request files](https://fastapi.tiangolo.com/tutorial/request-files/), [FastAPI forms and files](https://fastapi.tiangolo.com/tutorial/request-forms-and-files/), [urllib3 custom SNI](https://urllib3.readthedocs.io/en/stable/advanced-usage.html#custom-sni-hostname)). Security guidance ([OWASP SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)).
