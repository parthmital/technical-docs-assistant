# Research

Purpose: What evidence informed the design? Read when: Revisiting the workflow, provider or store.
Last verified: 2026-12-16.

## LangGraph and Model Calls

- The official LangGraph tutorial uses LLM relevance grading and conditional query rewriting. The Graph API supports typed state and conditional edges. These patterns fit an explicit retrieve-grade-rewrite loop, with a bounded retry count owned by the graph. [Agentic RAG tutorial](https://docs.langchain.com/oss/python/langgraph/agentic-rag), [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api).
- The brief's older adaptive RAG link redirected. Its CRAG reference, the Self-RAG write-up and community tutorials describe broader routing options including web search. I kept the fallback inside the indexed corpus so each answer remains traceable to an intentional source. [CRAG notebook](https://github.com/langchain-ai/langgraph/blob/main/examples/rag/langgraph_crag.ipynb), [Self-reflective RAG](https://www.langchain.com/blog/agentic-rag-with-langgraph), [LangChain Open Tutorial](https://langchain-opentutorial.gitbook.io/langchain-opentutorial/17-langgraph/02-structures/06-langgraph-agentic-rag), [FutureSmart AI tutorial](https://blog.futuresmart.ai/langgraph-rag-agent-tutorial-basics-to-advanced-multi-agent-ai-chatbot).
- OpenAI's SDK parses Structured Outputs with Pydantic. The configured chat model supports that mode, and the embedding API provides a small model under the same credentials. Typed output handles response shape. Application checks still enforce grading coverage and citation validity. Local inference would remove hosted data transfer but would introduce model installation and runtime requirements. [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [GPT-4o mini](https://developers.openai.com/api/docs/models/gpt-4o-mini), [Embeddings](https://developers.openai.com/api/docs/guides/embeddings).

## Vector Storage

- Chroma's persistent client is an appropriate local alternative when a maintained vector index is useful. An exact scan in SQLite and NumPy is simple for four technical guides and keeps vectors, document metadata and feedback under one storage system. Retrieval quality and larger-corpus latency depend on the workload. [Chroma clients](https://cookbook.chromadb.dev/core/clients/).

## Corpus and Ingestion

- The bundled notes cover FastAPI's upload, dependency, error and response contracts. The [source manifest](corpus/sources.json) maps each local guide to its official reference. File uploads use multipart form data. [FastAPI request files](https://fastapi.tiangolo.com/tutorial/request-files/), [FastAPI forms and files](https://fastapi.tiangolo.com/tutorial/request-forms-and-files/).
- The URL loader validates resolved addresses, pins the connection to a validated address, retains TLS hostname verification and refuses redirects. The design draws on the defensive guidance in these references. [OWASP SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html), [urllib3 custom SNI](https://urllib3.readthedocs.io/en/stable/advanced-usage.html#custom-sni-hostname).
