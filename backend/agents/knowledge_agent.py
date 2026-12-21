"""Knowledge agent: RAG with citations. If retrieval is weak it says so instead of guessing."""
import re

from backend.config import settings
from backend.llm import provider as llm
from backend.rag import store
from backend.security.injection_checks import UNTRUSTED_RULES, neutralize

SYSTEM = (
    "You answer questions using ONLY the numbered excerpts provided. Cite every claim like [1] or [2]. "
    "If the excerpts do not contain the answer, reply exactly: I could not find this in the uploaded documents. "
    "Do not do arithmetic; if numbers must be combined, say a calculation tool is needed. " + UNTRUSTED_RULES
)
NOT_FOUND = "I could not find this in the uploaded documents."


def run(question: str, provider: str | None = None, thread_id: str | None = None) -> dict:
    hits = store.search(question)
    good = [h for h in hits if h.score >= settings.rag_min_score]
    if not hits:
        return {"agent": "knowledge", "answer": "No documents are uploaded yet. Upload a file first.", "citations": []}
    if not good:
        return {"agent": "knowledge", "answer": NOT_FOUND, "citations": [], "best_score": hits[0].score}

    blocks, flags = [], []
    for i, h in enumerate(good, 1):
        clean, findings = neutralize(h.text)
        flags.append(bool(findings))
        blocks.append(f'<excerpt n="{i}" file="{h.filename}" page="{h.page}">\n{clean}\n</excerpt>')
    prompt = "\n\n".join(blocks) + f"\n\nQuestion: {question}"
    answer = llm.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], provider)

    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer) if 1 <= int(n) <= len(good)})
    bad = {int(n) for n in re.findall(r"\[(\d+)\]", answer)} - set(cited)
    for n in bad:  # remove citations to excerpts that do not exist
        answer = answer.replace(f"[{n}]", "")
    show = cited or list(range(1, len(good) + 1))
    citations = [{"n": n, "filename": good[n - 1].filename, "page": good[n - 1].page,
                  "chunk_id": good[n - 1].chunk_id, "score": good[n - 1].score,
                  "snippet": neutralize(good[n - 1].text)[0][:300], "flagged": flags[n - 1]} for n in show]
    return {"agent": "knowledge", "answer": answer.strip(), "citations": citations,
            "grounded": bool(cited), "injection_flagged": any(flags)}
