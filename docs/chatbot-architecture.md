# Chatbot architecture: LangChain and LangGraph

The chatbot uses LangChain model/message/tool interfaces and LangGraph workflow
execution. Azure remains the language-model provider; Samuel's KnowledgeService
remains the source of retrieval, catalogues, document extraction and form drafts.
LangChain is a local Python dependency, not an additional model or hosted service.

```mermaid
flowchart TD
    UI[Dashboard] --> API[FastAPI: JSON or SSE]
    API --> Memory[Completed demo turns: SQLite]
    Memory --> Context[LangChain typed and trimmed history]
    Context --> Graph[LangGraph: plan / tools / fallback / finish]
    Graph --> Model[LangChain AzureChatModel]
    Model --> Azure[Azure model]
    Graph --> Tools[LangChain StructuredTool]
    Tools --> Contract[ToolService: contract and public permissions]
    Contract --> Knowledge[Samuel KnowledgeService]
    Knowledge --> Evidence[Original evidence]
    Evidence --> Checks[Literal quotation checks]
    Checks --> Explanation[LangChain streaming AI explanation]
    Explanation --> API
    MCP[ChatGPT MCP connector] --> Contract
```

## Framework boundary

- `backend/langchain_model.py`: asynchronous BaseChatModel implementation. It
  delegates only HTTP/strict Azure SSE transport to `AzureAssistant`; all chatbot
  completion/stream calls run through LangChain. It deliberately preserves raw
  tool argument strings so rejected/malformed JSON is not silently reparsed.
- `backend/agent.py`: a real compiled StateGraph controls plan/tools/fallback/
  finish transitions. StructuredTool invokes ToolService with unchanged raw args.
  The public tool allowlist, 12 attempts including fallback, 8 planning rounds
  and a gather deadline (demo chat: 55 % of the turn budget) remain application policy.
- `backend/conversation.py`: HumanMessage/AIMessage history, last six completed
  pairs, trimmed by LangChain to 6000 content characters. Prior AI explanations
  and intermediate tool output are excluded. DemoStore owns durable history and
  browser-session deletion; the framework has no checkpointer/cache/store.
- Source validation and private-session authentication remain outside model
  discretion. Original quotes are checked before the separate AI explanation
  streams. Explicit REST operations still handle uploads/profile/form values.
  The public planner cannot write forms or call private tools.

The Azure adapter is custom because our existing transport enforces strict
stop-plus-DONE streaming completion, bounds, cancellation and exact provider
usage semantics. Replacing it with a default SDK parser would change these
behavioral guarantees. LangChain is responsible for model execution lifecycle;
transport validation and domain/source truthfulness remain explicit application
responsibilities. No additional Azure/Voyage keys or LangSmith account needed.

## Privacy and compatibility

LangSmith tracing is forced off around graph, model and tool execution, even
if the process has LANGSMITH_TRACING or LANGCHAIN_TRACING_V2 enabled. Model cache
is explicitly false even with a global LangChain cache. Tool/model verbosity is
false. Model output_version is pinned to v0 so LC_OUTPUT_VERSION=v1 cannot turn
our text SSE deltas into content-block lists. Only completed user-facing answer
pairs enter DemoStore. Session queries remain keyword-only and never use Voyage.

No frontend API changes: JSON /api/v1/frage, SSE /api/v1/chat/stream, history,
cookie/CSRF, MCP schemas and form endpoints retain their published contracts.
The framework migration does not implement Yehor's pending streaming UI or
activate the demo feature flag on the live server.

## Validation

245 tests passed, one data-dependent test skipped, on Python 3.12 and 3.14. A clean
Python 3.12 environment installed the full pinned lock plus both editable packages
and passed the complete suite. Dependencies add 25 pinned distributions without
upgrading existing locked packages. Independent review covers framework tracing,
cache, history isolation, tool caps and streaming compatibility.

Real Azure test through LangChain: ordinary completion succeeded; streamed reply
produced 7 real text deltas, first after 0.687 seconds and completed after 0.733s.
Both requests reported usage: 95 tokens total. This is a synthetic connection
check, not a benchmark of full RAG or real-user question quality. Metadata proof
is outside Git at .local/langchain-azure-smoke-20261105.json; no response text,
chat questions or credentials were stored in it. Missing usage/cost stays unknown.

Primary framework references:
- [LangChain models](https://docs.langchain.com/oss/python/langchain/models)
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [LangChain short-term memory](https://docs.langchain.com/oss/python/langchain/short-term-memory)
