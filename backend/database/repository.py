"""Data access layer. C# comparison: a repository class over Dapper/ADO.NET (plain SQL, parameterised)."""
import json
import sqlite3
from datetime import datetime, timezone

from backend.config import settings
from backend.database.models import SCHEMA


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def init() -> None:
    connect().close()


def _run(sql: str, params: tuple = (), fetch: str | None = None):
    conn = connect()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        if fetch == "all":
            return [dict(r) for r in cur.fetchall()]
        if fetch == "one":
            row = cur.fetchone()
            return dict(row) if row else None
        return cur.lastrowid
    finally:
        conn.close()


# ---- tasks ----
def add_task(title: str, priority: str = "medium", due_date: str | None = None, status: str = "open") -> int:
    return _run("INSERT INTO tasks(title,status,priority,due_date,created_at) VALUES (?,?,?,?,?)",
                (title, status, priority, due_date, now()))


def list_tasks(status: str | None = None) -> list[dict]:
    if status:
        return _run("SELECT * FROM tasks WHERE status=? ORDER BY id", (status,), "all")
    return _run("SELECT * FROM tasks ORDER BY id", fetch="all")


def seed_demo_tasks() -> int:
    """250 demo tasks, 175 done -> matches the '175 of 250' example."""
    if _run("SELECT COUNT(*) AS n FROM tasks", fetch="one")["n"] > 0:
        return 0
    conn = connect()
    try:
        rows = []
        for i in range(1, 251):
            status = "done" if i <= 175 else ("in_progress" if i <= 205 else "open")
            prio = ("high", "medium", "low")[i % 3]
            due = f"2026-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}"
            rows.append((f"Demo task {i}", status, prio, due, now()))
        conn.executemany("INSERT INTO tasks(title,status,priority,due_date,created_at) VALUES (?,?,?,?,?)", rows)
        conn.commit()
        return len(rows)
    finally:
        conn.close()


# ---- documents ----
def upsert_document(doc_id: str, filename: str, pages: int, chunks: int, flagged: int) -> None:
    _run("INSERT OR REPLACE INTO documents(id,filename,pages,chunks,flagged_chunks,created_at) VALUES (?,?,?,?,?,?)",
         (doc_id, filename, pages, chunks, flagged, now()))


def list_documents() -> list[dict]:
    return _run("SELECT * FROM documents ORDER BY created_at DESC", fetch="all")


def delete_document_row(doc_id: str) -> None:
    _run("DELETE FROM documents WHERE id=?", (doc_id,))


# ---- approvals ----
def create_approval(thread_id: str, kind: str, payload: dict) -> int:
    return _run("INSERT INTO approvals(thread_id,kind,payload,created_at) VALUES (?,?,?,?)",
                (thread_id, kind, json.dumps(payload), now()))


def get_approval(approval_id: int) -> dict | None:
    row = _run("SELECT * FROM approvals WHERE id=?", (approval_id,), "one")
    if row:
        row["payload"] = json.loads(row["payload"])
    return row


def list_approvals(status: str | None = None) -> list[dict]:
    rows = (_run("SELECT * FROM approvals WHERE status=? ORDER BY id DESC", (status,), "all") if status
            else _run("SELECT * FROM approvals ORDER BY id DESC", fetch="all"))
    for r in rows:
        r["payload"] = json.loads(r["payload"])
    return rows


def decide_approval(approval_id: int, decision: str) -> bool:
    """Only a pending approval can be decided, and only once. Returns True if changed."""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision must be 'approved' or 'rejected'")
    conn = connect()
    try:
        cur = conn.execute("UPDATE approvals SET status=?, decided_at=? WHERE id=? AND status='pending'",
                           (decision, now(), approval_id))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


# ---- emails ----
def create_email(approval_id: int | None, to_addr: str, subject: str, body: str) -> int:
    return _run("INSERT INTO emails(approval_id,to_addr,subject,body) VALUES (?,?,?,?)",
                (approval_id, to_addr, subject, body))


def get_email(email_id: int) -> dict | None:
    return _run("SELECT * FROM emails WHERE id=?", (email_id,), "one")


def link_email_approval(email_id: int, approval_id: int) -> None:
    _run("UPDATE emails SET approval_id=? WHERE id=?", (approval_id, email_id))


def mark_email_sent(email_id: int) -> None:
    _run("UPDATE emails SET status='sent', sent_at=? WHERE id=?", (now(), email_id))


def list_emails() -> list[dict]:
    return _run("SELECT * FROM emails ORDER BY id DESC", fetch="all")


# ---- traces / messages / reports ----
def log_trace(thread_id: str | None, agent: str, tool: str, args=None, result=None,
              provider: str | None = None, duration_ms: int = 0, tokens: int = 0) -> None:
    def short(x):
        s = x if isinstance(x, str) else json.dumps(x, default=str)
        return s[:1500]
    _run("INSERT INTO traces(ts,thread_id,agent,tool,args,result,provider,duration_ms,tokens) VALUES (?,?,?,?,?,?,?,?,?)",
         (now(), thread_id, agent, tool, short(args or ""), short(result or ""), provider, duration_ms, tokens))


def list_traces(thread_id: str | None = None, limit: int = 200) -> list[dict]:
    if thread_id:
        return _run("SELECT * FROM traces WHERE thread_id=? ORDER BY id LIMIT ?", (thread_id, limit), "all")
    return _run("SELECT * FROM traces ORDER BY id DESC LIMIT ?", (limit,), "all")


def _title_from(text: str) -> str:
    t = " ".join((text or "").split())
    return (t[:45].rstrip() + "…") if len(t) > 45 else (t or "New chat")


def add_message(thread_id: str, role: str, content: str) -> None:
    ts = now()
    _run("INSERT INTO messages(thread_id,role,content,ts) VALUES (?,?,?,?)", (thread_id, role, content, ts))
    # first user message becomes the chat title (like ChatGPT); later messages only bump updated_at
    _run("INSERT OR IGNORE INTO threads(thread_id,title,created_at,updated_at) VALUES (?,?,?,?)",
         (thread_id, _title_from(content) if role == "user" else "New chat", ts, ts))
    _run("UPDATE threads SET updated_at=? WHERE thread_id=?", (ts, thread_id))


def list_chats(limit: int = 100) -> list[dict]:
    """Sidebar list, newest first. Legacy threads (no threads row) still appear."""
    return _run("""
        SELECT m.thread_id AS thread_id,
               COALESCE(t.title, (SELECT content FROM messages x WHERE x.thread_id=m.thread_id AND x.role='user'
                                  ORDER BY x.id LIMIT 1), 'New chat') AS title,
               COALESCE(t.updated_at, MAX(m.ts)) AS updated_at,
               COUNT(*) AS messages
        FROM messages m LEFT JOIN threads t ON t.thread_id = m.thread_id
        GROUP BY m.thread_id ORDER BY updated_at DESC, MAX(m.id) DESC LIMIT ?""", (limit,), "all")


def rename_thread(thread_id: str, title: str) -> None:
    title = _title_from(title)
    ts = now()
    _run("INSERT INTO threads(thread_id,title,created_at,updated_at) VALUES (?,?,?,?) "
         "ON CONFLICT(thread_id) DO UPDATE SET title=excluded.title", (thread_id, title, ts, ts))


def delete_thread(thread_id: str) -> None:
    _run("DELETE FROM messages WHERE thread_id=?", (thread_id,))
    _run("DELETE FROM threads WHERE thread_id=?", (thread_id,))


def recent_messages(thread_id: str, limit: int = 8, max_chars: int = 1200) -> list[dict]:
    rows = _run("SELECT role, content FROM messages WHERE thread_id=? ORDER BY id DESC LIMIT ?", (thread_id, limit), "all")
    return [{"role": r["role"], "content": r["content"][:max_chars]} for r in reversed(rows)]


def list_messages(thread_id: str) -> list[dict]:
    return _run("SELECT * FROM messages WHERE thread_id=? ORDER BY id", (thread_id,), "all")


def list_threads() -> list[dict]:
    return _run("""SELECT thread_id, MIN(ts) AS started, COUNT(*) AS messages,
                   (SELECT content FROM messages m2 WHERE m2.thread_id=m.thread_id AND role='user' ORDER BY id LIMIT 1) AS first_question
                   FROM messages m GROUP BY thread_id ORDER BY started DESC""", fetch="all")


def save_report(topic: str, markdown: str) -> int:
    return _run("INSERT INTO reports(topic,markdown,created_at) VALUES (?,?,?)", (topic, markdown, now()))
