# LangChain chatbot migration

Markus requests LangChain for the chatbot. Apply this within backend/ while
preserving the published MCP/REST/stream contract, no-login demo and ownership
of Knowledge/Frontend. This implements the requested internal migration;
no change in product permissions or source guarantees is authorized.

## Chosen approach

A model-only LangChain wrapper would leave tool orchestration hand-written.
Replacing all source/session/transport logic with framework defaults would lose
our validated quotation, expiry/deletion and strict Azure stream guarantees.
Use LangChain BaseChatModel/messages/StructuredTool with a bounded LangGraph
StateGraph for planning and dispatch. LangGraph owns the planning/tool transitions;
application guards still enforce six attempts, four model rounds, output limits,
timeouts, public-only tools, and source verification before any final explanation.

The custom LangChain Azure model adapter delegates only HTTP transport to the
already tested Azure code (including genuine strict SSE parsing). All bot model
invocations/streams use the LangChain model interface. This avoids a second,
unvalidated provider path and introduces no new API keys or cloud service.
Expose the actual raw choice only as private generation metadata for backward
compatibility with strict tool-plan validation; never stream that metadata.

## Memory and tools

Read completed turns from DemoStore into LangChain HumanMessage/AIMessage values,
trim to the last six pairs and a 6000-character content budget using trim_messages.
Use that as untrusted context for standalone-query resolution. The store remains
the only persistent memory: no checkpointer retaining intermediate model/tool
outputs, no cross-browser history. Interrupted generations remain unsaved.

Register only public tools as LangChain StructuredTool adapters. All invocations
still go through ToolService and its complete normative contract; Azure receives
its existing compatible schema view. Unknown/private tool attempts are blocked
and count toward the same cap. The demo uses DemoExecutor keyword-only retrieval.
Private form/profile/upload operations stay explicitly controlled REST calls.

## Privacy and compatibility

Force LangSmith tracing off at every graph/model/tool boundary, including when
tracing environment variables are set by the local machine. Do not enable model
caches or checkpoint storage. No question/tool arguments in anonymous telemetry.
Exact original quote validation, provider token accounting, semaphore/rate limits,
CSRF/session identity, cleanup ordering and cancellation behavior stay intact.
No changes to knowledge/, frontend/, operational services or public repository.

## Verification and delivery

All current231 tests plus framework identity/graph routing/isolation/history/
tracing regressions must pass. Run Python3.12 and3.14, resolve dependency pins
under existing lock constraints, install from the completed lock in a clean env,
perform one real Azure LangChain call/stream with public synthetic content and
independent review. Test before every push. Merge only our private backend work.
The live release remains pinned until matching parser/index and UI integration.
