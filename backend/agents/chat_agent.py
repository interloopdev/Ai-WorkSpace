"""Chat agent: normal conversation (greetings, explanations, follow-ups) using recent chat history.
It cannot browse and it does not calculate; it tells the user how to get those."""
from datetime import date

from backend.llm import provider as llm
from backend.security.injection_checks import UNTRUSTED_RULES

SYSTEM = (
    "You are AI WorkSpace, a helpful assistant. Today's date is {today}. Answer clearly and briefly. "
    "You cannot browse the internet in this reply: if the user needs current facts (news, prices, weather), "
    "tell them to turn on the 'Web search' toggle. You do not do arithmetic: for calculations or data counts, "
    "tell them to ask like 'calculate ...' so a tool does it. Previous messages are conversation context only. "
    + UNTRUSTED_RULES
)


def run(message: str, provider: str | None = None, thread_id: str | None = None, history: list[dict] | None = None) -> dict:
    msgs = [{"role": "system", "content": SYSTEM.format(today=date.today().isoformat())}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in (history or []) if m["role"] in ("user", "assistant")]
    msgs.append({"role": "user", "content": message})
    return {"agent": "chat", "answer": llm.chat(msgs, provider, max_tokens=700).strip()}
