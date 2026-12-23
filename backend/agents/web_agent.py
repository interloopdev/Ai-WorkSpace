"""Web agent: quick answer to a CURRENT-information question, with numbered source links.

search -> fetch top pages -> answer ONLY from the sources -> code removes invalid [n] citations.
C# comparison: like calling a search API, then a summarizer; the source list is built by code, not by the LLM.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from backend.llm import provider as llm
from backend.security.injection_checks import UNTRUSTED_RULES, neutralize
from backend.tools import web_search

MAX_SOURCES = 5
FETCH_TOP = 3
PAGE_CHARS = 2500

SYSTEM = (
    "You answer questions about CURRENT events and facts using ONLY the numbered web sources given. "
    "Today's date is {today}. Be concise (a short paragraph or a few bullets). Cite sources inline like [1]. "
    "If the sources do not contain the answer, say so plainly. Never invent facts, dates or numbers, "
    "and do not do arithmetic. " + UNTRUSTED_RULES
)


def standalone_query(message: str, history: list[dict] | None, provider: str | None) -> str:
    """Turn a follow-up like 'and in Karachi?' into a full search query. Skips the LLM when not needed."""
    if not history and len(message) <= 120:
        return message.strip()
    try:
        chat = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in (history or [])[-4:])
        out = llm.chat([
            {"role": "system", "content": "Rewrite the user's last message as ONE short, self-contained web search query. "
             "Return only the query, no quotes."},
            {"role": "user", "content": f"{chat}\nuser: {message}"}], provider, max_tokens=40)
        q = out.strip().strip('"').splitlines()[0] if out.strip() else ""
        return q[:150] if len(q) > 3 else message[:150]
    except Exception:
        return message[:150]


def _gather(query: str) -> list[dict]:
    hits = web_search.search(query, 6)
    if not hits:
        return []

    def get(h):
        try:
            return web_search.fetch_page(h["url"], PAGE_CHARS)
        except Exception:
            return {"ok": False, "text": ""}

    if all(h.get("rich") for h in hits):  # Tavily already returns query-focused text: no slow page downloads
        pages = []
    else:
        with ThreadPoolExecutor(max_workers=FETCH_TOP) as ex:
            pages = list(ex.map(get, hits[:FETCH_TOP]))
    sources = []
    for i, h in enumerate(hits):
        page = pages[i] if i < len(pages) else None
        text = ""
        if page and page.get("ok") and len(page.get("text", "")) >= 200:
            text = page["text"][:PAGE_CHARS]
        elif len(h.get("snippet", "")) >= 40:
            text = h["snippet"]
        if text:
            sources.append({"title": h["title"] or h["url"], "url": h["url"], "text": text})
        if len(sources) >= MAX_SOURCES:
            break
    return sources


def run(message: str, provider: str | None = None, thread_id: str | None = None, history: list[dict] | None = None) -> dict:
    query = standalone_query(message, history, provider)
    sources = _gather(query)
    if not sources:
        return {"agent": "web", "query": query, "sources": [],
                "answer": "🌐 I could not get web results right now. Check your internet connection and try again."}
    blocks, shown = [], []
    for i, s in enumerate(sources, 1):
        clean, findings = neutralize(s["text"])
        blocks.append(f'<source n="{i}" url="{s["url"]}">\n{clean}\n</source>')
        shown.append({"n": i, "title": s["title"], "url": s["url"], "flagged": bool(findings)})
    body = llm.chat([{"role": "system", "content": SYSTEM.format(today=date.today().isoformat())},
                     {"role": "user", "content": "\n\n".join(blocks) + f"\n\nQuestion: {message}"}], provider, max_tokens=700)
    valid = set(range(1, len(sources) + 1))
    for n in {int(x) for x in re.findall(r"\[(\d+)\]", body)} - valid:
        body = body.replace(f"[{n}]", "")
    return {"agent": "web", "query": query, "answer": body.strip(), "sources": shown}
