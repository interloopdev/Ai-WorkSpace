"""Supervisor: decides which specialist steps are needed. Rules first (fast, testable, free).
Input is the USER's message only - never document text.
No rule matched? -> if the message looks like it is about uploaded documents -> knowledge, else plain chat."""
import os
import re

ORDER = ["research", "web", "developer", "data", "knowledge", "action"]
RULES = {
    "research": r"\b(research|report on|deep dive|state of the art|compare .{0,40}(frameworks|tools|libraries|models|options))\b",
    "web": r"\b(latest|news|currently|right now|weather|exchange rate|(stock|share) price|price of|who won|score of|"
           r"search (the )?(web|internet|online)|web search|google it|look up online|"
           r"current (price|ceo|president|prime minister|version|status|news|weather|rate))\b",
    "developer": r"\b(repo|repository|code review|review (the |this )?code|bugs?|unit tests?|write tests|static analysis)\b",
    "data": r"\b(how many|count|percentage|percent|calculate|calculation|average|sum of|overdue|"
            r"(completed|done|pending|open) tasks|task (stats|summary|status))\b|\d\s*[-+*/]\s*\d",
    "knowledge": r"\b(document|documents|pdf|docx|uploaded|according to|in the (file|doc|paper)|cite|citations?)\b",
    "action": r"\b(e-?mail|mail (it|this|me)|send (it|this|an?|the)|draft|(create|add|new) (a |an )?task|remind me)\b",
}
CALC_RE = r"\b(calculate|calculation)\b|\d\s*(%|percent)\s*of\b|\d\s*[-+*/]\s*\d"
EXPLICIT_WEB = r"\b(search (the )?(web|internet|online)|web search|google it|look up online)\b"


def _docs_look_relevant(request: str) -> bool:
    """True when the knowledge base has a chunk that is close to the question."""
    try:
        from backend.rag import store
        hits = store.search(request, 1)
        return bool(hits) and hits[0].score >= float(os.getenv("RAG_ROUTE_SCORE", "0.5"))
    except Exception:
        return False


def plan(request: str, provider: str | None = None) -> list[str]:
    text = request.lower()
    steps = [a for a in ORDER if re.search(RULES[a], text)]
    if "research" in steps and "web" in steps:
        steps.remove("web")
    if "web" in steps and "knowledge" in steps and not re.search(EXPLICIT_WEB, text):
        steps.remove("web")
    if steps:
        return steps
    return ["knowledge"] if _docs_look_relevant(request) else ["chat"]


def plan_with_web(request: str) -> list[str]:
    """Used when the user switched the Web search toggle ON."""
    text = request.lower()
    if re.search(CALC_RE, text):  # a calculation is never a web question: the calculator tool answers it
        return ["data"]
    steps = ["web"]
    if re.search(RULES["action"], text):
        steps.append("action")
    return steps
