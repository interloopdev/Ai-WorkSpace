import json

from fastapi.testclient import TestClient

from backend.config import ROOT
from backend.main import app

client = TestClient(app)
DOC = ROOT / "sample_data" / "documents" / "langgraph_notes.txt"


def test_health_and_agents():
    assert client.get("/api/health").json()["status"] == "ok"
    assert len(client.get("/api/agents").json()) == 5


def test_upload_and_chat_with_citations(fake_llm):
    r = client.post("/api/documents/upload", files={"file": ("langgraph_notes.txt", DOC.read_bytes())})
    assert r.status_code == 200 and r.json()["chunks"] >= 1
    fake_llm.responder = lambda m: "Checkpoints save state [1]."
    res = client.post("/api/chat", json={"message": "According to the document, what does a checkpointer do?"}).json()
    assert res["status"] == "done" and res["citations"][0]["filename"] == "langgraph_notes.txt"


def test_bad_upload_type_rejected():
    r = client.post("/api/documents/upload", files={"file": ("virus.exe", b"MZ")})
    assert r.status_code == 400


def test_approval_flow_over_http(fake_llm):
    fake_llm.responder = lambda m: json.dumps({"subject": "Hi", "body": "Hello"})
    res = client.post("/api/chat", json={"message": "Email bob@example.com a short hello"}).json()
    assert res["status"] == "awaiting_approval"
    aid = res["approval"]["approval_id"]
    assert client.get("/api/approvals", params={"status": "pending"}).json()[0]["id"] == aid
    done = client.post(f"/api/approvals/{aid}", json={"decision": "approve"}).json()
    assert done["status"] == "done" and "executed" in done["answer"].lower()
    assert client.post(f"/api/approvals/{aid}", json={"decision": "approve"}).status_code == 409  # only once


def test_code_review_endpoint_is_sandboxed(fake_llm):
    fake_llm.responder = lambda m: "```python\nfrom stats_utils import average\ndef test_a():\n    assert average([1]) == 1\n```"
    ok = client.post("/api/code-review", json={"repo_path": "sample_data/buggy_repo", "run_tests": False}).json()
    assert ok["results"][0]["findings"]
    bad = client.post("/api/code-review", json={"repo_path": "/etc"}).json()
    assert "outside" in bad["results"][0]["error"].lower() or "not found" in bad["results"][0]["error"].lower()
