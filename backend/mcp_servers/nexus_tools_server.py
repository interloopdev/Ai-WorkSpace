"""MCP server exposing Nexus write-tools over stdio.
Run standalone:  python -m backend.mcp_servers.nexus_tools_server
Each tool enforces its own permissions (send_email re-checks the approval in the DB).
C# comparison: a separate microservice with its own authorization, called through a standard protocol."""
from mcp.server.fastmcp import FastMCP

from backend.database import repository
from backend.tools import email_tool

mcp = FastMCP("nexus-tools")


@mcp.tool()
def list_tasks(status: str | None = None) -> list[dict]:
    """List tasks, optionally filtered by status (open, in_progress, done)."""
    return repository.list_tasks(status)


@mcp.tool()
def create_task(title: str, priority: str = "medium", due_date: str | None = None) -> dict:
    """Create a task. Priority must be low, medium or high."""
    if priority not in ("low", "medium", "high"):
        raise ValueError("priority must be low, medium or high")
    return {"task_id": repository.add_task(title[:200], priority, due_date), "status": "created"}


@mcp.tool()
def send_email(email_id: int) -> dict:
    """Send a drafted email. Fails unless a human approved it."""
    return email_tool.send(email_id)


if __name__ == "__main__":
    mcp.run()
