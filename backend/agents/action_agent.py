"""Action agent: drafts external actions (email / task). It NEVER executes them.
Execution happens only after a human approval row exists (see graph/workflow.py and tools/email_tool.py)."""
import re
from datetime import date

from backend.config import settings
from backend.database import repository
from backend.llm import provider as llm
from backend.security.injection_checks import UNTRUSTED_RULES, neutralize
from backend.security.permissions import ToolError
from backend.tools import email_tool

EMAIL_SYSTEM = ('Draft an email. Return JSON {"subject": str, "body": str}. Professional, short. Use the provided '
                "context only; do not invent facts or numbers. " + UNTRUSTED_RULES)
TASK_SYSTEM = ('Extract a task. Return JSON {"title": str, "priority": "low|medium|high", "due_date": "YYYY-MM-DD or null"}.')
EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def detect_kind(request: str) -> str:
    return "email" if re.search(r"e-?mail|mail\b|send", request, re.I) else "task"


def draft(request: str, context: str, provider: str | None, thread_id: str) -> dict:
    kind = detect_kind(request)
    if kind == "email":
        to = (EMAIL_RX.findall(request) or [settings.default_email_to])[0]  # recipient comes from the USER message only
        ctx, _ = neutralize(context[:4000])
        try:
            data = llm.chat_json([{"role": "system", "content": EMAIL_SYSTEM},
                                  {"role": "user", "content": f"Request: {request}\n\nContext:\n{ctx}"}], provider)
            subject, body = str(data["subject"])[:200], str(data["body"])[:6000]
        except Exception:
            subject, body = "Message from Nexus AI", (ctx or request)[:6000]
        email_id = email_tool.create_draft(to, subject, body)
        payload = {"email_id": email_id, "to": to, "subject": subject, "body": body}
    else:
        try:
            data = llm.chat_json([{"role": "system", "content": TASK_SYSTEM}, {"role": "user", "content": request}], provider)
            title = str(data.get("title") or request)[:200]
            prio = data.get("priority") if data.get("priority") in ("low", "medium", "high") else "medium"
            due = data.get("due_date")
            due = date.fromisoformat(due).isoformat() if due else None
        except Exception:
            title, prio, due = request[:200], "medium", None
        payload = {"title": title, "priority": prio, "due_date": due}
    approval_id = repository.create_approval(thread_id, kind, payload)
    if kind == "email":
        repository.link_email_approval(payload["email_id"], approval_id)
    return {"kind": kind, "payload": payload, "approval_id": approval_id}


def execute(approval_id: int) -> dict:
    """Runs the approved action. Re-checks the DB: only status 'approved' may pass."""
    ap = repository.get_approval(approval_id)
    if not ap or ap["status"] != "approved":
        raise PermissionError("Action not approved")
    p = ap["payload"]
    if settings.use_mcp:
        from backend.mcp import client
        if ap["kind"] == "email":
            return client.call_tool("send_email", {"email_id": p["email_id"]})
        return client.call_tool("create_task", {"title": p["title"], "priority": p["priority"], "due_date": p["due_date"]})
    if ap["kind"] == "email":
        return email_tool.send(p["email_id"])
    if ap["kind"] == "task":
        return {"task_id": repository.add_task(p["title"], p["priority"], p["due_date"]), "status": "created"}
    raise ToolError("Unknown action kind")
