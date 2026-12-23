"""Shared workflow state. C# comparison: the context object passed through a state machine / saga."""
from typing import Any, TypedDict


class NexusState(TypedDict, total=False):
    request: str
    provider: str
    thread_id: str
    plan: list[str]
    step: int
    context: str            # text produced by earlier steps (e.g. a research report for the email step)
    results: list[dict]
    options: dict[str, Any]  # repo_path, generate_tests, run_tests
    approval_id: int
    approval: dict
    action_status: str
    answer: str
    history: list[dict]      # last few chat messages (role, content) for follow-up questions
