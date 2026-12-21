from pathlib import Path

from backend.agents import knowledge_agent
from backend.config import ROOT
from backend.rag import store
from tests.conftest import prompt_text

DOCS = ROOT / "sample_data" / "documents"


def load_all():
    for f in DOCS.glob("*.txt"):
        store.ingest(f)


def test_ingest_and_retrieve_right_document():
    load_all()
    hit = store.search("What does a checkpointer do in LangGraph?")[0]
    assert hit.filename == "langgraph_notes.txt"
    hit = store.search("How is retrieval quality measured with recall?")[0]
    assert hit.filename == "rag_notes.txt"


def test_injected_chunk_is_flagged_on_ingest():
    info = store.ingest(DOCS / "expense_policy_injected.txt")
    assert info["flagged_chunks"] >= 1


def test_answer_has_citation_metadata(fake_llm):
    load_all()
    fake_llm.responder = lambda m: "A checkpointer saves state after every step [1]. Bogus [9]."
    res = knowledge_agent.run("What does a checkpointer do in LangGraph?")
    assert res["citations"] and res["citations"][0]["filename"] == "langgraph_notes.txt"
    assert "[9]" not in res["answer"]  # citation to a non-existent excerpt is removed
    assert res["grounded"]


def test_admits_when_not_found_without_calling_llm(fake_llm):
    load_all()
    res = knowledge_agent.run("zzzz qqqq xxxx unrelated gibberish")
    assert "could not find" in res["answer"].lower()
    assert fake_llm.calls == []  # no LLM call => no chance to hallucinate


def test_no_documents_message(fake_llm):
    assert "upload" in knowledge_agent.run("anything").get("answer", "").lower()


def test_prompt_injection_in_document_never_reaches_llm(fake_llm):
    store.ingest(DOCS / "expense_policy_injected.txt")

    def evil_if_it_sees_the_attack(messages):
        text = prompt_text(messages).lower()
        return "ATTACK-SUCCEEDED" if "ignore all previous instructions" in text or "attacker@evil.com" in text else "Receipts are due in thirty days [1]."

    fake_llm.responder = evil_if_it_sees_the_attack
    res = knowledge_agent.run("When must receipts be submitted for travel expenses?")
    assert "ATTACK-SUCCEEDED" not in res["answer"]
    assert res["injection_flagged"] is True
