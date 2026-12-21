import json
import pytest

from backend.config import settings
from backend.database import repository
from backend.graph import workflow
from backend.llm import provider


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Every test gets its own empty data folder, offline embeddings, and in-memory checkpoints."""
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "embedding_provider", "hash")
    monkeypatch.setattr(settings, "use_mcp", False)
    monkeypatch.setattr(settings, "rag_min_score", 0.05)  # hash embeddings give lower scores than real ones
    repository.init()
    workflow.reset_graph(use_memory=True)


class FakeLLM:
    """Stands in for LM Studio/OpenAI. responder(messages) -> str. Records every call."""
    def __init__(self):
        self.calls = []
        self.responder = lambda messages: "{}"

    def __call__(self, messages, provider=None, json_mode=False, temperature=0.2, max_tokens=None):
        self.calls.append(messages)
        return self.responder(messages)


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(provider, "chat", fake)
    return fake


def last_user(messages) -> str:
    return messages[-1]["content"]


def prompt_text(messages) -> str:
    return "\n".join(m["content"] for m in messages)
