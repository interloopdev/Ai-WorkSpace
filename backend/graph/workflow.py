"""LangGraph workflow: supervisor -> (agents in plan order) -> finalize, with a human approval pause.

C# comparison: a state machine / durable workflow (think Durable Functions or MassTransit sagas).
  - state       = NexusState (shared context)
  - nodes       = async/sync handlers
  - edges       = transitions; conditional edges = switch on state
  - checkpoint  = state saved per thread_id so the run can pause (interrupt) and resume later
"""
import functools
import sqlite3
import time
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from backend.agents import (action_agent, chat_agent, data_agent, developer_agent, knowledge_agent, research_agent,
                            supervisor, web_agent)
from backend.config import settings
from backend.database import repository
from backend.graph.state import NexusState
from backend.llm import provider as llm

NODE_FOR = {"knowledge": "knowledge", "research": "research", "developer": "developer",
            "data": "data", "action": "action_draft", "web": "web", "chat": "chat"}


def _traced(agent: str):
    """Decorator: log every node call (agent, duration, provider, tokens) to the traces table."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(state: NexusState):
            start = time.perf_counter()
            llm.LAST_USAGE.update(tokens=0)
            try:
                out = fn(state)
                err = None
            except Exception as exc:  # one failing agent must not crash the whole graph
                err = f"{type(exc).__name__}: {exc}"
                out = {"results": state.get("results", []) + [{"agent": agent, "answer": f"⚠️ {agent} failed: {err}", "error": err}],
                       "step": state.get("step", 0) + 1}
            repository.log_trace(state.get("thread_id"), agent, "node", state.get("request", "")[:200],
                                 err or str(out.get("answer") or out.get("results", [{}])[-1].get("answer", ""))[:300],
                                 state.get("provider"), int((time.perf_counter() - start) * 1000), llm.LAST_USAGE.get("tokens", 0))
            return out
        return wrapper
    return deco


def _append(state: NexusState, result: dict) -> dict:
    return {"results": state.get("results", []) + [result], "step": state.get("step", 0) + 1,
            "context": (state.get("context", "") + "\n\n" + result.get("answer", ""))[-8000:]}


@_traced("supervisor")
def supervisor_node(state: NexusState):
    plan = state.get("plan") or supervisor.plan(state["request"], state.get("provider"))
    return {"plan": plan, "step": 0, "results": [], "context": "", "answer": f"plan={plan}"}


def route_node(state: NexusState):
    return {}


def route(state: NexusState) -> str:
    i, plan = state.get("step", 0), state["plan"]
    return NODE_FOR[plan[i]] if i < len(plan) else "finalize"


@_traced("knowledge")
def knowledge_node(state):
    return _append(state, knowledge_agent.run(state["request"], state.get("provider"), state.get("thread_id")))


@_traced("research")
def research_node(state):
    return _append(state, research_agent.run(state["request"], state.get("provider"), state.get("thread_id")))


@_traced("web")
def web_node(state):
    return _append(state, web_agent.run(state["request"], state.get("provider"), state.get("thread_id"), state.get("history")))


@_traced("chat")
def chat_node(state):
    return _append(state, chat_agent.run(state["request"], state.get("provider"), state.get("thread_id"), state.get("history")))


@_traced("developer")
def developer_node(state):
    o = state.get("options") or {}
    return _append(state, developer_agent.run(o.get("repo_path"), state.get("provider"), o.get("generate_tests", True),
                                              o.get("run_tests", False), state.get("thread_id"), state["request"]))


@_traced("data")
def data_node(state):
    return _append(state, data_agent.run(state["request"], state.get("provider"), state.get("thread_id")))


@_traced("action_draft")
def action_draft_node(state):
    d = action_agent.draft(state["request"], state.get("context", ""), state.get("provider"), state["thread_id"])
    return {"approval_id": d["approval_id"], "approval": {"kind": d["kind"], **d["payload"], "approval_id": d["approval_id"]}}


def action_approve_node(state):
    """Pauses the graph. NOTHING with side effects runs before interrupt() because the node restarts on resume."""
    approval_id = state["approval_id"]
    interrupt({"approval_id": approval_id, "approval": state["approval"], "message": "Human approval required"})
    # --- resumed: the DATABASE is the source of truth, not the resume payload ---
    row = repository.get_approval(approval_id)
    if row and row["status"] == "approved":
        outcome = action_agent.execute(approval_id)
        status, text = "executed", f"✅ Approved and executed: {outcome}"
    elif row and row["status"] == "rejected":
        status, text = "rejected", "🛑 Rejected by user. Nothing was executed."
    else:
        status, text = "not_approved", "⏸️ No approval on record. Nothing was executed."
    repository.log_trace(state.get("thread_id"), "action", "approval_result", {"approval_id": approval_id}, text,
                         state.get("provider"))
    res = {"agent": "action", "answer": text, "approval": state.get("approval"), "status": status}
    return {**_append(state, res), "action_status": status}


def finalize_node(state):
    results = state.get("results", [])
    if len(results) == 1:
        answer = results[0].get("answer", "")
    else:
        answer = "\n\n---\n\n".join(f"### {r.get('agent', '').title()}\n{r.get('answer', '')}" for r in results)
    return {"answer": answer}


def build_graph(checkpointer=None):
    g = StateGraph(NexusState)
    g.add_node("supervisor", supervisor_node)
    g.add_node("route", route_node)
    for name, fn in (("knowledge", knowledge_node), ("research", research_node), ("developer", developer_node),
                     ("data", data_node), ("web", web_node), ("chat", chat_node), ("action_draft", action_draft_node), ("action_approve", action_approve_node),
                     ("finalize", finalize_node)):
        g.add_node(name, fn)
    g.add_edge(START, "supervisor")
    g.add_edge("supervisor", "route")
    g.add_conditional_edges("route", route, {**{v: v for v in NODE_FOR.values()}, "finalize": "finalize"})
    for n in ("knowledge", "research", "developer", "data", "web", "chat", "action_approve"):
        g.add_edge(n, "route")
    g.add_edge("action_draft", "action_approve")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer or make_checkpointer())


_SQLITE_CONN = None


def make_checkpointer():
    """SQLite checkpoints survive restarts (approval can be resumed later). Falls back to memory."""
    global _SQLITE_CONN
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        _SQLITE_CONN = sqlite3.connect(settings.data_dir / "checkpoints.db", check_same_thread=False)
        return SqliteSaver(_SQLITE_CONN)
    except Exception:
        return MemorySaver()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def reset_graph(use_memory: bool = True):
    global _graph
    _graph = build_graph(MemorySaver() if use_memory else None)


def _snapshot(thread_id: str) -> dict:
    cfg = {"configurable": {"thread_id": thread_id}}
    st = get_graph().get_state(cfg)
    v = st.values or {}
    waiting = bool(st.next)
    return {"thread_id": thread_id, "status": "awaiting_approval" if waiting else "done",
            "plan": v.get("plan", []), "answer": v.get("answer", ""),
            "approval": v.get("approval") if waiting else None,
            "results": v.get("results", []),
            "citations": [c for r in v.get("results", []) for c in r.get("citations", [])],
            "sources": [s for r in v.get("results", []) for s in r.get("sources", [])]}


def _footer(snap: dict) -> str:
    """Sources / citations kept as text in the saved chat, so re-opened chats still show them."""
    out = ""
    if snap.get("sources") and "## References" not in snap.get("answer", ""):
        out += "\n\n**Sources**\n" + "\n".join(
            f"{s['n']}. [{s.get('title') or s['url']}]({s['url']})" for s in snap["sources"] if s.get("url") and s.get("n"))
    if snap.get("citations"):
        out += "\n\n**Citations**\n" + "\n".join(
            f"[{c.get('n')}] {c.get('filename')} (page {c.get('page')})" for c in snap["citations"] if c.get("filename"))
    return out


def start(request: str, provider: str | None = None, thread_id: str | None = None,
          plan: list[str] | None = None, options: dict | None = None) -> dict:
    thread_id = thread_id or uuid.uuid4().hex[:12]
    provider = llm.resolve_provider(provider)
    cfg = {"configurable": {"thread_id": thread_id}}
    history = repository.recent_messages(thread_id)          # BEFORE adding the new message
    repository.add_message(thread_id, "user", request)
    # Reset per-message state: the checkpoint remembers the previous message of this chat, and a stale
    # plan/results would make the 2nd question run the 1st question's plan.
    init = {"request": request, "provider": provider, "thread_id": thread_id, "options": options or {},
            "history": history, "plan": plan, "step": 0, "results": [], "context": "", "answer": "",
            "approval": None, "approval_id": None, "action_status": ""}
    get_graph().invoke(init, cfg)
    snap = _snapshot(thread_id)
    shown = snap["answer"] if snap["status"] == "done" else (
        "⏸️ Waiting for your approval. Review the draft in the Approvals tab.\n\n" + _approval_preview(snap["approval"]))
    repository.add_message(thread_id, "assistant", shown + _footer(snap))
    snap["answer"] = shown
    return snap


def _approval_preview(a: dict | None) -> str:
    if not a:
        return ""
    if a.get("kind") == "email":
        return f"**To:** {a['to']}\n**Subject:** {a['subject']}\n\n{a['body']}"
    return f"**New task:** {a.get('title')} (priority {a.get('priority')}, due {a.get('due_date')})"


def resume(thread_id: str) -> dict:
    """Call AFTER the approval row was decided via the API. The graph re-reads the DB decision."""
    cfg = {"configurable": {"thread_id": thread_id}}
    st = get_graph().get_state(cfg)
    if not st.next:
        raise LookupError("No paused workflow for this thread (it may have finished or the server state was lost).")
    get_graph().invoke(Command(resume="check-db"), cfg)
    snap = _snapshot(thread_id)
    repository.add_message(thread_id, "assistant", snap["answer"] + _footer(snap))
    return snap
