"""Chat history endpoints (mounted by tools_routes.py, so main.py needs no change).
C# comparison: a ChatsController (list, get, rename, delete, send)."""
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.agents import supervisor
from backend.database import repository
from backend.graph import workflow
from backend.llm.provider import LLMUnavailable
from backend.security.permissions import ToolError

router = APIRouter(prefix="/chats")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class SendRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    provider: str | None = None
    thread_id: str | None = Field(default=None, max_length=64)
    web_search: bool = False


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def _check(thread_id: str) -> str:
    if not ID_RE.match(thread_id):
        raise HTTPException(400, "Invalid chat id")
    return thread_id


@router.post("/send")
def send(req: SendRequest):
    if req.thread_id:
        _check(req.thread_id)
    if req.provider not in (None, "local", "openai"):
        raise HTTPException(400, "Invalid provider")
    plan = supervisor.plan_with_web(req.message) if req.web_search else None
    try:
        return workflow.start(req.message, req.provider, req.thread_id, plan)
    except LLMUnavailable as exc:
        raise HTTPException(503, str(exc))
    except (ToolError, ValueError) as exc:
        raise HTTPException(400, str(exc))


@router.get("")
def list_chats():
    return repository.list_chats()


@router.get("/{thread_id}")
def get_chat(thread_id: str):
    _check(thread_id)
    msgs = repository.list_messages(thread_id)
    if not msgs:
        raise HTTPException(404, "Chat not found")
    title = next((c["title"] for c in repository.list_chats(500) if c["thread_id"] == thread_id), "Chat")
    return {"thread_id": thread_id, "title": title,
            "messages": [{"role": m["role"], "content": m["content"], "ts": m["ts"]} for m in msgs]}


@router.patch("/{thread_id}")
def rename(thread_id: str, body: RenameRequest):
    _check(thread_id)
    if not repository.list_messages(thread_id):
        raise HTTPException(404, "Chat not found")
    repository.rename_thread(thread_id, body.title)
    return {"thread_id": thread_id, "title": body.title.strip()}


@router.delete("/{thread_id}")
def delete(thread_id: str):
    _check(thread_id)
    repository.delete_thread(thread_id)
    return {"deleted": thread_id}
