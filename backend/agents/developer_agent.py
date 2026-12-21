"""Developer agent: read-only repo analysis, bug report with suggested diffs, generated tests."""
import re
from pathlib import Path

from backend.llm import provider as llm
from backend.security.injection_checks import UNTRUSTED_RULES, wrap_untrusted
from backend.security.permissions import resolve_repo_root
from backend.tools import repo_tool

REVIEW_SYSTEM = (
    "You are a senior code reviewer. You get static-analysis findings and the source files. "
    "Write a markdown review: ## Architecture summary, ## Bugs (each with file:line, why it is a bug, and a suggested "
    "fix as a unified diff in a ```diff block), ## Other risks. Only report issues visible in the code shown. "
    "You must NOT claim to have run anything. Never output commands to execute. " + UNTRUSTED_RULES
)
TEST_SYSTEM = (
    "Write ONE pytest file for the given Python module. Import the module by its plain name (it is on PYTHONPATH). "
    "Include tests that expose the listed bugs. Use only pytest and the standard library: no network, no files, "
    "no subprocess. Return ONLY a ```python code block. " + UNTRUSTED_RULES
)


def extract_repo_path(text: str) -> str | None:
    for tok in re.findall(r"[^\s\"']+", text):
        tok = tok.strip(",;()")
        if ("/" in tok or "\\" in tok) and not tok.startswith("http"):
            try:
                resolve_repo_root(tok)
                return tok
            except Exception:
                continue
    return None


def run(repo_path: str | None, provider: str | None = None, generate_tests: bool = True,
        run_tests: bool = False, thread_id: str | None = None, request: str = "") -> dict:
    repo_path = repo_path or extract_repo_path(request)
    if not repo_path:
        return {"agent": "developer", "answer": "Please give a repository path inside an allowed folder, "
                "for example `sample_data/buggy_repo`."}
    root = resolve_repo_root(repo_path)
    files = repo_tool.list_tree(root)
    findings = repo_tool.static_scan(root)
    flagged_files = sorted({f.file for f in findings})[:5]
    snippets = []
    for rel in flagged_files or files[:3]:
        snippets.append(wrap_untrusted(repo_tool.read_file(root, rel), rel))
    fx = "\n".join(f"- {f.rule} {f.file}:{f.line} [{f.severity}] {f.message}" for f in findings) or "(none)"
    prompt = f"Files: {files[:50]}\n\nStatic findings:\n{fx}\n\nSources:\n" + "\n\n".join(snippets)
    review = llm.chat([{"role": "system", "content": REVIEW_SYSTEM}, {"role": "user", "content": prompt}], provider, max_tokens=2000)

    tests: dict = {}
    py_target = next((f for f in flagged_files if f.endswith(".py")), None)
    if generate_tests and py_target:
        mod = Path(py_target).stem
        bugs = "\n".join(f"- line {f.line}: {f.message}" for f in findings if f.file == py_target)
        raw = llm.chat([{"role": "system", "content": TEST_SYSTEM},
                        {"role": "user", "content": f"Module name: {mod}\nKnown issues:\n{bugs}\n\n"
                         + wrap_untrusted(repo_tool.read_file(root, py_target), py_target)}], provider, max_tokens=1500)
        m = re.search(r"```(?:python)?\s*(.*?)```", raw, re.S)
        code = (m.group(1) if m else raw).strip()
        valid, why = repo_tool.validate_generated_test(code)
        tests = {"module": py_target, "code": code, "validation": why if not valid else "ok"}
        tests["run_result"] = (repo_tool.run_tests_sandboxed(root, code) if (run_tests and valid)
                               else {"executed": False, "reason": "not requested" if valid else why})
    return {"agent": "developer", "answer": review, "findings": [f.dict() for f in findings],
            "files": files, "tests": tests, "read_only": True}
