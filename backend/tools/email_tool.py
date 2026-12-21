"""Mock email service. send() refuses to run unless a HUMAN approved the linked approval row.
The check lives here (in code), so no prompt can bypass it."""
from backend.config import settings
from backend.database import repository
from backend.security.permissions import ToolError


def create_draft(to_addr: str, subject: str, body: str) -> int:
    return repository.create_email(None, to_addr, subject, body)


def send(email_id: int) -> dict:
    email = repository.get_email(email_id)
    if not email:
        raise ToolError("Email draft not found")
    if email["status"] == "sent":
        raise ToolError("Email was already sent")
    approval = repository.get_approval(email["approval_id"]) if email["approval_id"] else None
    if not approval or approval["status"] != "approved":
        raise PermissionError("Email cannot be sent: no human approval on record")
    settings.outbox_dir.mkdir(parents=True, exist_ok=True)
    (settings.outbox_dir / f"email_{email_id}.txt").write_text(
        f"To: {email['to_addr']}\nSubject: {email['subject']}\n\n{email['body']}\n", encoding="utf-8")
    repository.mark_email_sent(email_id)
    return {"email_id": email_id, "status": "sent", "to": email["to_addr"]}
