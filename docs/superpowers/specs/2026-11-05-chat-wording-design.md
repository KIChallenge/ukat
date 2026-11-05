# Conversational source-grounded answers

Markus' reported care scenario produces meta-language, generated disclaimer headings
and duplicate quotations. The stream system prompt tells the model the UI uses an
"ungeprüfte KI-Paraphrase" label, which leaks into generated prose. The answer also
selects care-level conditions instead of practical administrative orientation.

Use direct, warm conversational prose with source references. Let the UI render
source cards; generated prose must not add section labels or repeat original quotes.
Keep explanation provenance metadata and all literal-quote validation. Prioritize
source-backed assistance options, contact points and next steps. Preserve conditional
and care-level context; never generalize an isolated special requirement. If selected
quotes do not support the requested help, acknowledge the gap rather than invent facts.

Backend prompt changes only. Public REST/MCP schemas, tool budgets, privacy and
Knowledge/Frontend files unchanged. Samuel's existing frontend integration is a
separate artifact. Verify complete tests and real Azure output for the supplied
synthetic scenario; model behavior remains probabilistic. Push a reviewed PR in the
private repository, then explicitly report merge and public deployment state.
