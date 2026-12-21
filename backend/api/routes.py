"""REST endpoints. C# comparison: one or more ASP.NET Core controllers."""
import re
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.api.schemas import ApprovalDecision, ChatRequest, CodeReviewRequest, ResearchRequest
from backend.config import settings
from backend.database import repository
from backend.graph import workflow
from backend.llm.provider import LLMUnavailable
from backend.rag import store
from backend.rag.loader import SUPPORTED
from backend.security.permissions import ToolError

router = APIRouter(prefix="/api")
MAX_UPLOAD_MB = 25


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except LLMUnavailable as exc:
        raise HTTPException(503, str(exc))
    except (ToolError, ValueError) as exc:
        raise HTTPException(400, str(exc))


@router.get("/health")
def health():
    return {"status": "ok", "default_provider": settings.default_provider,
            "embedding_provider": settings.embedding_provider, "mcp": settings.use_mcp,
            "openai_configured": bool(settings.openai_api_key)}


@router.get("/agents")
def agents():
    return [{"id": "knowledge", "name": "Knowledge Agent", "does": "RAG over uploaded docs with citations"},
            {"id": "research", "name": "Research Agent", "does": "Web search + sourced report"},
            {"id": "developer", "name": "Developer Agent", "does": "Read-only code review + generated tests"},
            {"id": "data", "name": "Data Agent", "does": "SQL / calculator tools (LLM never does math)"},
            {"id": "action", "name": "Action Agent", "does": "Drafts emails/tasks, waits for human approval"}]


@router.post("/documents/upload")
async def upload(file: UploadFile = File(...)):
    name = Path(file.filename or "upload").name
    if Path(name).suffix.lower() not in SUPPORTED:
        raise HTTPException(400, f"Unsupported type. Allowed: {sorted(SUPPORTED)}")
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    dest = settings.upload_dir / f"{uuid.uuid4().hex[:8]}_{re.sub(r'[^A-Za-z0-9._-]', '_', name)}"
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    if dest.stat().st_size > MAX_UPLOAD_MB * 1024 * 1024:
        dest.unlink()
        raise HTTPException(413, f"File larger than {MAX_UPLOAD_MB} MB")
    return _run(store.ingest, dest, name)


@router.get("/documents")
def documents():
    return repository.list_documents()


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    store.delete_document(doc_id)
    return {"deleted": doc_id}


@router.post("/chat")
def chat(req: ChatRequest):
    return _run(workflow.start, req.message, req.provider, req.thread_id)


@router.post("/research")
def research(req: ResearchRequest):
    plan = ["research"] + (["action"] if req.email_to else [])
    message = req.topic + (f" -- email the report to {req.email_to}" if req.email_to else "")
    return _run(workflow.start, message, req.provider, None, plan)


@router.post("/code-review")
def code_review(req: CodeReviewRequest):
    opts = {"repo_path": req.repo_path, "generate_tests": req.generate_tests, "run_tests": req.run_tests}
    return _run(workflow.start, f"Review the code in {req.repo_path}", req.provider, None, ["developer"], opts)


@router.get("/approvals")
def approvals(status: str | None = None):
    return repository.list_approvals(status)


@router.post("/approvals/{approval_id}")
def decide(approval_id: int, body: ApprovalDecision):
    ap = repository.get_approval(approval_id)
    if not ap:
        raise HTTPException(404, "Approval not found")
    if ap["status"] != "pending":
        raise HTTPException(409, f"Already {ap['status']}")
    repository.decide_approval(approval_id, "approved" if body.decision == "approve" else "rejected")
    try:
        return workflow.resume(ap["thread_id"])
    except LookupError as exc:
        # Decision is saved, but the paused workflow is gone (e.g. checkpoint DB deleted).
        raise HTTPException(409, f"Decision saved, but cannot resume: {exc}")


@router.get("/history")
def history(thread_id: str | None = None):
    return repository.list_messages(thread_id) if thread_id else repository.list_threads()


@router.get("/traces")
def traces(thread_id: str | None = None):
    return repository.list_traces(thread_id)


@router.get("/emails")
def emails():
    return repository.list_emails()
