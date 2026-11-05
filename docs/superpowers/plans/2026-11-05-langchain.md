# LangChain chatbot implementation plan

> **For agentic workers:** use independent implementations with bounded file ownership and integration review.

**Goal:** Run the chatbot model, message handling, streaming and public agent workflow through LangChain/LangGraph.

**Architecture:** BaseChatModel adapts the proven Azure HTTP transport; LangGraph models planning/tool/fallback transitions; StructuredTool wraps validated ToolService. Completed-only DemoStore remains the storage boundary.

**Tech Stack:** Python3.12+, existing FastAPI/httpx/SQLite, LangChain1.x and LangGraph1.x with exact resolved lock pins.

## Global constraints

Private repository only; preserve all API contracts, public-only agent, six tool
attempts/four rounds, no Voyage for browser inputs, cancellation/usage/quote
checks and source truthfulness. Do not touch knowledge/ or frontend/. No external
LangSmith tracing regardless of process environment.

### Task1: LangChain model adapter (root)

Files backend/langchain_model.py, backend/assistant.py, tests/test_langchain.py.
- [x] Add model identity/async completion/streaming and tracing-off tests RED.
- [x] AzureChatModel(BaseChatModel) exposes _agenerate and _astream using
  assistant._complete_http(body,meter) and _stream_http(body,meter); raw choice
  stays internal in generation_info. Disable cache and callbacks, trace context off.
- [x] Preserve facade complete/stream_complete signatures and HTTP body contracts;
  verify old assistant, usage, personalisation and stream tests GREEN.

### Task2: Graph public agent and tools (agent)

Files backend/agent.py, tests/test_langchain_agent.py.
- [x] Keep AgentResult/evidence_from/PublicAgent.definitions/gather interfaces.
  New tests prove a real CompiledStateGraph and StructuredTool path, interleaved
  tool selection, caps, blocked private tools and tracing-disabled boundaries.
- [x] Replace manual planning round loop with request-scoped StateGraph nodes
  plan/tools/fallback/finish; conditional edges handle budgets and failure.
  Preserve every previous failure/trace/usage behavior using tests/test_agent.py.
- [x] StructuredTool calls validated ToolService; malformed raw JSON, IDs and
  contract args remain rejected, all attempts counted including fallback.

### Task3: Typed history/prompt and dependencies (root)

Files backend/conversation.py, backend/demo_api.py, pyproject.toml,
requirements.lock, tests/test_langchain.py.
- [x] Tests bound whole history pairs and ensure original answer only, no previous
  explanation/claims to user confirmation or source evidence.
- [x] Implement history_messages(turns) using HumanMessage/AIMessage and
  trim_messages; pass serialized typed history inside the existing context JSON
  shape so API/model test fixtures stay compatible. LangChain handles trimming.
- [x] Resolve and pin new packages without unrelated upgrades; pip check and a
  clean lock install validate deploy reproducibility.

### Task4: Review, proof and handoff (root + reviewer)

- [x] Full backend+Knowledge suite both Python3.12/3.14, strict network/memory
  tracing regression and independent review. Fix all blockers with regressions.
- [x] One real Azure call and stream through LangChain; provider token counts,
  chunk count/timing, no content/credentials persisted in public artifacts.
- [x] Update docs/aufgaben.md, frontend-api.md and LangChain architecture note;
  SSE, endpoints and no-login UI remain unchanged for Yehor.
- [x] Commit/push only our branch to private repository and integrate main under
  existing authorization, tests before push. Preserve pinned live release.

## Result

245 passed,1 skipped Python3.12(clean lock install) and3.14. Independent model/graph
review passed after pinning text output version. Real Azure completion+stream
through the LangChain model:7 deltas,first0.687s,95 measured tokens across2 calls.
Only backend/dependency/docs/test changes; live release remains pinned.
