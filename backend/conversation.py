"""Bounded LangChain message history, sourced only from completed demo turns."""
from langchain_core.messages import AIMessage, HumanMessage, trim_messages


def history_messages(turns):
    messages=[]
    for turn in turns[-6:]:
        messages.extend([HumanMessage(content=turn['frage']),
            AIMessage(content=turn['antwort'].get('antwort','')[:700])])
    return trim_messages(messages,max_tokens=6000,
        token_counter=lambda items:sum(len(m.content) for m in items),strategy='last',
        start_on='human',end_on='ai',include_system=False,allow_partial=False)
