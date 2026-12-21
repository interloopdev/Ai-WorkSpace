import pytest

from backend.config import ROOT
from backend.database import repository
from backend.security.permissions import ToolError
from backend.tools import email_tool, repo_tool

REPO = ROOT / "sample_data" / "buggy_repo"


def test_static_scan_finds_all_seeded_bugs():
    rules = {(f.file, f.rule) for f in repo_tool.static_scan(REPO)}
    expected = {("stats_utils.py", "PY004"), ("stats_utils.py", "PY007"), ("stats_utils.py", "PY003"),
                ("cart.py", "PY002"), ("cart.py", "PY006"), ("cart.py", "PY001"),
                ("OrderService.cs", "CS001"), ("OrderService.cs", "CS002"), ("OrderService.cs", "CS003")}
    assert expected <= rules


def test_repo_reader_blocks_traversal():
    with pytest.raises(ToolError):
        repo_tool.read_file(REPO, "../../backend/config.py")


@pytest.mark.parametrize("code", [
    "import subprocess\ndef test_x(): subprocess.run(['ls'])",
    "import socket\ndef test_x(): pass",
    "def test_x(): eval('1')",
    "def test_x(): open('/etc/passwd').read()",
    "import os\ndef test_x(): os.system('ls')",
])
def test_generated_test_validator_rejects_dangerous_code(code):
    assert repo_tool.validate_generated_test(code)[0] is False


def test_generated_test_validator_accepts_plain_pytest():
    code = "from stats_utils import average\nimport pytest\ndef test_empty():\n    with pytest.raises(ZeroDivisionError):\n        average([])"
    assert repo_tool.validate_generated_test(code) == (True, "ok")


def test_tests_not_run_without_docker_or_flag(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    out = repo_tool.run_tests_sandboxed(REPO, "def test_x():\n    assert True")
    assert out["executed"] is False


def test_email_cannot_be_sent_without_approval():
    eid = email_tool.create_draft("a@b.com", "Hi", "Body")
    with pytest.raises(PermissionError):
        email_tool.send(eid)
    aid = repository.create_approval("t1", "email", {"email_id": eid})
    repository.link_email_approval(eid, aid)
    with pytest.raises(PermissionError):  # approval exists but still pending
        email_tool.send(eid)
    repository.decide_approval(aid, "rejected")
    with pytest.raises(PermissionError):
        email_tool.send(eid)
    assert repository.get_email(eid)["status"] == "draft"


def test_approval_can_only_be_decided_once():
    aid = repository.create_approval("t1", "task", {"title": "x"})
    assert repository.decide_approval(aid, "approved") is True
    assert repository.decide_approval(aid, "rejected") is False
    assert repository.get_approval(aid)["status"] == "approved"
