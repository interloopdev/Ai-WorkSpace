"""Permission helpers. Rule: the LLM never gets raw filesystem / shell / SQL access - tools enforce limits."""
from pathlib import Path

from backend.config import settings


class ToolError(Exception):
    """A tool refused the request (bad args, forbidden path, ...). Safe to show to the user."""


SECRET_NAMES = {".env", ".env.local", "id_rsa", "id_ed25519", "credentials.json", "secrets.json"}
SECRET_SUFFIXES = {".pem", ".key", ".pfx", ".p12"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "bin", "obj", ".idea", ".vscode"}


def is_secret_file(path: Path) -> bool:
    return path.name.lower() in SECRET_NAMES or path.suffix.lower() in SECRET_SUFFIXES


def safe_resolve(base: Path, user_path: str) -> Path:
    """Resolve user_path inside base. Blocks '../' traversal, absolute escapes and symlink escapes."""
    base = base.resolve()
    target = (base / user_path).resolve()
    if target != base and base not in target.parents:
        raise ToolError(f"Path escapes the allowed folder: {user_path}")
    if is_secret_file(target):
        raise ToolError("Access to secret files is not allowed")
    return target


def resolve_repo_root(path_str: str) -> Path:
    """The code agent may only open folders under REPO_ROOTS."""
    from backend.config import ROOT
    p = Path(path_str)
    candidates = [p] if p.is_absolute() else [Path.cwd() / p, ROOT / p]
    for cand in candidates:
        cand = cand.resolve()
        if cand.is_dir():
            for allowed in settings.allowed_repo_roots:
                if cand == allowed or allowed in cand.parents:
                    return cand
            raise ToolError("Repository is outside the allowed REPO_ROOTS folders")
    raise ToolError(f"Repository folder not found: {path_str}")
