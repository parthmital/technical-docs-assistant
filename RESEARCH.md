# Research

Purpose: What evidence informed the design? Read when: Revisiting the workflow, provider or store.
Last verified: 2026-12-16.

## LangGraph and Model Calls

- The official LangGraph tutorial uses LLM relevance grading and conditional query rewriting. The Graph API supports typed state and conditional edges. These patterns fit an explicit retrieve-grade-rewrite loop, with a bounded retry count owned by the graph. [Agentic RAG tutorial](https://docs.langchain.com/oss/python/langgraph/agentic-rag), [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api).
- The brief's older adaptive RAG link redirected. Its CRAG reference, the Self-RAG write-up and community tutorials describe broader routing options including web search. I kept the fallback inside the indexed corpus so each answer remains traceable to an intentional source. [CRAG notebook](https://github.com/langchain-ai/langgraph/blob/main/examples/rag/langgraph_crag.ipynb), [Self-reflective RAG](https://www.langchain.com/blog/agentic-rag-with-langgraph), [LangChain Open Tutorial](https://langchain-opentutorial.gitbook.io/langchain-opentutorial/17-langgraph/02-structures/06-langgraph-agentic-rag), [FutureSmart AI tutorial](https://blog.futuresmart.ai/langgraph-rag-agent-tutorial-basics-to-advanced-multi-agent-ai-chatbot).
- DeepSeek's OpenAI-compatible Chat Completions API supports JSON Output. The application sends the expected schema, checks it with Pydantic, and retries once if the model emits blank content. Graph checks enforce grading coverage and citation validity. The chat provider uses the supplied DeepSeek credential. [DeepSeek API quick start](https://api-docs.deepseek.com/), [JSON Output](https://api-docs.deepseek.com/guides/json_mode/).

## Vector Storage

- Chroma's persistent client is an appropriate local alternative when a maintained vector index is useful. An exact scan in SQLite and NumPy is simple for four technical guides and keeps vectors, document metadata and feedback under one storage system. Retrieval quality and larger-corpus latency depend on the workload. [Chroma clients](https://cookbook.chromadb.dev/core/clients/).
- FastEmbed 0.9.1 runs the quantised English BGE small model on the CPU. It adds a model download and a local ONNX runtime. It avoids a separate embedding credential and hosted passage embedding. A hosted embedding API would reduce local setup but add a second network dependency to indexing and search. [FastEmbed model registry](https://qdrant.tech/documentation/embeddings/fastembed/), [FastEmbed CPU guide](https://qdrant.tech/documentation/tutorials-basics/generate-embeddings-fastembed/).

## Corpus and Ingestion

- The bundled notes cover FastAPI's upload, dependency, error and response contracts. The [source manifest](corpus/sources.json) maps each local guide to its official reference. File uploads use multipart form data. [FastAPI request files](https://fastapi.tiangolo.com/tutorial/request-files/), [FastAPI forms and files](https://fastapi.tiangolo.com/tutorial/request-forms-and-files/).
- The URL loader validates resolved addresses, pins the connection to a validated address, retains TLS hostname verification and refuses redirects. The design draws on the defensive guidance in these references. [OWASP SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html), [urllib3 custom SNI](https://urllib3.readthedocs.io/en/stable/advanced-usage.html#custom-sni-hostname).
