"""Read-only repository tools + static bug scanner + sandboxed test runner.
C# comparison: like Roslyn analyzers (static rules) plus a locked-down 'dotnet test' in a container."""
import ast
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

from backend.config import settings
from backend.security.permissions import SKIP_DIRS, ToolError, is_secret_file, safe_resolve

CODE_EXT = {".py", ".cs", ".ts", ".js", ".sql", ".md", ".json", ".csproj", ".txt"}
MAX_FILES, MAX_READ = 300, 40_000


@dataclass
class Finding:
    rule: str
    file: str
    line: int
    severity: str
    message: str

    def dict(self):
        return asdict(self)


def list_tree(root: Path) -> list[str]:
    files = []
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts) or not p.is_file():
            continue
        if p.suffix.lower() in CODE_EXT and not is_secret_file(p):
            files.append(str(p.relative_to(root)).replace("\\", "/"))
        if len(files) >= MAX_FILES:
            break
    return files


def read_file(root: Path, rel: str) -> str:
    p = safe_resolve(root, rel)
    if not p.is_file() or p.suffix.lower() not in CODE_EXT:
        raise ToolError("Not a readable source file")
    return p.read_text(encoding="utf-8", errors="replace")[:MAX_READ]


def _scan_python(rel: str, src: str) -> list[Finding]:
    out: list[Finding] = []
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return [Finding("PY000", rel, exc.lineno or 1, "high", f"Syntax error: {exc.msg}")]
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            out.append(Finding("PY001", rel, node.lineno, "medium", "Bare 'except:' hides real errors"))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.args.defaults + [d for d in node.args.kw_defaults if d]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    out.append(Finding("PY002", rel, node.lineno, "high",
                                       f"Mutable default argument in '{node.name}' is shared between calls"))
        if isinstance(node, ast.Compare) and any(isinstance(o, (ast.Eq, ast.NotEq)) for o in node.ops) \
                and any(isinstance(c, ast.Constant) and c.value is None for c in node.comparators):
            out.append(Finding("PY003", rel, node.lineno, "low", "Use 'is None' instead of '== None'"))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and isinstance(node.right, ast.Call) \
                and getattr(node.right.func, "id", "") == "len":
            out.append(Finding("PY004", rel, node.lineno, "high", "Division by len(...) can raise ZeroDivisionError on empty input"))
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("eval", "exec"):
            out.append(Finding("PY005", rel, node.lineno, "high", "eval/exec on dynamic input is a code-injection risk"))
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "execute" and node.args \
                and isinstance(node.args[0], (ast.JoinedStr, ast.BinOp)):
            out.append(Finding("PY006", rel, node.lineno, "high", "SQL built with string formatting - use parameters (SQL injection)"))
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "range" and node.args \
                and isinstance(node.args[-1], ast.BinOp) and isinstance(node.args[-1].op, ast.Add) \
                and isinstance(node.args[-1].left, ast.Call) and getattr(node.args[-1].left.func, "id", "") == "len":
            out.append(Finding("PY007", rel, node.lineno, "medium", "range(len(x) + n) is a likely off-by-one / IndexError"))
    return out


_CS_RULES = [
    ("CS001", r"catch\s*(\([^)]*\))?\s*\{\s*\}", "medium", "Empty catch block swallows exceptions"),
    ("CS002", r"\.Result\b|\.Wait\(\)", "high", "Blocking on a Task (.Result/.Wait) can deadlock; use await"),
    ("CS003", r"\"\s*(SELECT|UPDATE|DELETE|INSERT)\b[^\"]*\"\s*\+", "high", "SQL built by string concatenation (SQL injection)"),
    ("CS004", r"async\s+void\s+(?!.*(EventArgs|object sender))", "medium", "async void hides exceptions; return Task"),
]


def _scan_generic(rel: str, src: str) -> list[Finding]:
    out = []
    for lineno, line in enumerate(src.splitlines(), 1):
        for rule, rx, sev, msg in _CS_RULES:
            if rel.endswith(".cs") and re.search(rx, line, re.I if rule == "CS003" else 0):
                out.append(Finding(rule, rel, lineno, sev, msg))
    return out


def static_scan(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for rel in list_tree(root):
        p = root / rel
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if rel.endswith(".py"):
            findings += _scan_python(rel, src)
        elif rel.endswith(".cs"):
            findings += _scan_generic(rel, src)
    return findings


FORBIDDEN_IMPORTS = {"subprocess", "socket", "shutil", "requests", "httpx", "urllib", "ctypes", "multiprocessing", "pty"}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open"}


def validate_generated_test(code: str) -> tuple[bool, str]:
    """LLM-written test code is untrusted. Reject anything that touches network/processes/files."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"syntax error: {exc.msg}"
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module.split(".")[0]]
        if any(n in FORBIDDEN_IMPORTS for n in names):
            return False, f"forbidden import: {names}"
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in FORBIDDEN_CALLS:
            return False, f"forbidden call: {node.func.id}"
        if isinstance(node, ast.Attribute) and node.attr in ("system", "popen", "rmtree", "remove", "unlink"):
            return False, f"forbidden attribute: {node.attr}"
    return True, "ok"


def run_tests_sandboxed(repo: Path, test_code: str, timeout_s: int = 60) -> dict:
    """Run generated pytest code inside Docker: no network, read-only repo mount, CPU/memory/pid limits."""
    ok, why = validate_generated_test(test_code)
    if not ok:
        return {"executed": False, "reason": f"rejected by validator ({why})"}
    if not shutil.which("docker"):
        if not settings.allow_unsafe_local_tests:
            return {"executed": False, "reason": "Docker not found. Tests are not run outside a sandbox "
                    "(set ALLOW_UNSAFE_LOCAL_TESTS=true only on a throw-away machine)."}
        with tempfile.TemporaryDirectory() as td:
            Path(td, "test_generated.py").write_text(test_code, encoding="utf-8")
            proc = subprocess.run(["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", td],
                                  cwd=repo, capture_output=True, text=True, timeout=timeout_s,
                                  env={"PYTHONPATH": str(repo), "PATH": "/usr/bin:/bin:/usr/local/bin"})
            return {"executed": True, "sandbox": "NONE (unsafe local)", "exit_code": proc.returncode,
                    "output": (proc.stdout + proc.stderr)[-3000:]}
    with tempfile.TemporaryDirectory() as td:
        tf = Path(td, "test_generated.py")
        tf.write_text(test_code, encoding="utf-8")
        cmd = ["docker", "run", "--rm", "--network", "none", "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
               "--read-only", "--tmpfs", "/tmp", "-e", "PYTHONPATH=/work/repo", "-e", "PYTHONDONTWRITEBYTECODE=1",
               "-v", f"{repo}:/work/repo:ro", "-v", f"{tf}:/work/test_generated.py:ro", "-w", "/work",
               settings.sandbox_image, "pytest", "-q", "-p", "no:cacheprovider", "/work/test_generated.py"]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return {"executed": True, "sandbox": "docker", "exit_code": -1, "output": "Timed out"}
        return {"executed": True, "sandbox": "docker", "exit_code": proc.returncode,
                "output": (proc.stdout + proc.stderr)[-3000:]}
