"""Read-only SQL tool. C# comparison: a db user with SELECT-only rights on a few tables, no dynamic DDL.
Enforced by SQLite itself (read-only connection + authorizer callback), not by trusting the LLM.
"""
import re
import sqlite3
import time

from backend.config import settings
from backend.database import repository
from backend.security.permissions import ToolError

ALLOWED_TABLES = {"tasks", "documents", "reports"}
SCHEMA_HINT = ("tasks(id, title, status['open'|'in_progress'|'done'], priority['low'|'medium'|'high'], due_date, created_at); "
               "documents(id, filename, pages, chunks); reports(id, topic, created_at)")
_OK, _DENY = sqlite3.SQLITE_OK, sqlite3.SQLITE_DENY


def _authorizer(action, arg1, arg2, db_name, source):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", 33)):
        return _OK
    if action == sqlite3.SQLITE_READ:
        return _OK if arg1 in ALLOWED_TABLES else _DENY
    return _DENY


def run_select(sql: str, params: tuple = (), max_rows: int = 200, timeout_s: float = 3.0) -> dict:
    repository.init()
    stmt = sql.strip().rstrip(";").strip()
    if not stmt:
        raise ToolError("Empty query")
    if ";" in stmt:
        raise ToolError("Only a single statement is allowed")
    if not re.match(r"(?is)^(select|with)\b", stmt):
        raise ToolError("Only SELECT queries are allowed")
    conn = sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.set_authorizer(_authorizer)
    deadline = time.monotonic() + timeout_s
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
    try:
        cur = conn.execute(stmt, params)
        rows = [dict(r) for r in cur.fetchmany(max_rows)]
        return {"sql": stmt, "columns": [d[0] for d in cur.description or []], "rows": rows,
                "truncated": len(rows) == max_rows}
    except sqlite3.DatabaseError as exc:
        raise ToolError(f"Query refused or failed: {exc}")
    finally:
        conn.close()
