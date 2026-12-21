"""Supervisor: decides which specialist steps are needed. Rules first (fast, testable, free),
LLM classification only when no rule matches. Input is the USER's message only - never document text."""
import re

from backend.llm import provider as llm

ORDER = ["research", "developer", "data", "knowledge", "action"]
RULES = {
    "research": r"\b(research|latest|news|web search|search the web|online|trends?|state of the art|report on|internet)\b",
    "developer": r"\b(repo|repository|code review|review (the |this )?code|bugs?|unit tests?|write tests|static analysis)\b",
    "data": r"\b(how many|count|percentage|percent|calculate|calculation|average|sum of|overdue|"
            r"(completed|done|pending|open) tasks|task (stats|summary|status))\b|\d\s*[-+*/]\s*\d",
    "knowledge": r"\b(document|documents|pdf|docx|uploaded|according to|in the (file|doc|paper)|cite|citations?)\b",
    "action": r"\b(e-?mail|mail (it|this|me)|send (it|this|an?|the)|draft|(create|add|new) (a |an )?task|remind me)\b",
}


def plan(request: str, provider: str | None = None) -> list[str]:
    text = request.lower()
    steps = [a for a in ORDER if re.search(RULES[a], text)]
    if steps:
        return steps
    try:  # ambiguous request: ask the LLM, then VALIDATE its answer against the allowed list
        data = llm.chat_json([
            {"role": "system", "content": 'Classify the request. Return JSON {"agents": [...]} using only: '
             "knowledge (questions about uploaded documents), research (web research), developer (code review), "
             "data (numbers/tasks stats), action (email/task creation)."},
            {"role": "user", "content": request}], provider)
        picked = [a for a in ORDER if a in (data.get("agents") or [])]
        return picked or ["knowledge"]
    except Exception:
        return ["knowledge"]
