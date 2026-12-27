"""PostToolUse hook (matcher: Write|Edit|MultiEdit).

Runs after every file edit. On a violation it prints the problem to stderr and
exits 2, which Claude Code feeds back to the agent so it fixes the issue.
Exit 0 means clean, or nothing to check. Stdlib only; launched through `uv run`.

Tunable: MAX_FILE_LINES (default 300; the rules file says ~200 is fine).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

MAX_FILE_LINES = int(os.environ.get("MAX_FILE_LINES", "300"))
SKIP_DIRS = {
    "node_modules", ".git", "dist", "build", "vendor", ".venv", "__pycache__",
    ".ruff_cache", ".pytest_cache", ".mypy_cache", "_to_delete",
}
SKIP_SUFFIXES = {
    ".md", ".txt", ".json", ".lock", ".svg", ".png", ".jpg", ".yml", ".yaml", ".toml", ".csv",
}
COMMENTED_CODE = re.compile(r"^\s*(//|#)\s*[A-Za-z_][\w.]*\s*(\(.*\)|=[^=].*)[;{]?\s*$")
COMMENT_ALLOWED = re.compile(r"TODO|FIXME|NOTE|e\.g\.|i\.e\.")


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def edited_file() -> Path | None:
    try:
        event = json.load(sys.stdin)
        raw = (event.get("tool_input") or {}).get("file_path", "")
    except (ValueError, AttributeError):
        return None
    path = Path(raw) if raw else None
    return path if path and path.is_file() else None


def is_checkable(path: Path) -> bool:
    if path.suffix.lower() in SKIP_SUFFIXES:
        return False
    return not SKIP_DIRS.intersection(path.parts)


def count_lines(text: str) -> int:
    return len(text.splitlines())


def previous_line_count(path: Path, project: Path) -> int | None:
    """Line count of the committed version, or None if untracked / no commit yet."""
    try:
        rel = path.resolve().relative_to(project.resolve()).as_posix()
        out = subprocess.run(
            ["git", "show", f"HEAD:{rel}"], cwd=project, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=10,
        )
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return None
    return count_lines(out.stdout) if out.returncode == 0 else None


def check_length(path: Path, project: Path) -> list[str]:
    lines = count_lines(path.read_text(encoding="utf-8", errors="replace"))
    if lines <= MAX_FILE_LINES:
        return []
    previous = previous_line_count(path, project)
    if previous is not None and previous > MAX_FILE_LINES and lines <= previous:
        return []  # legacy long file that did not grow: not blocked
    return [f"- {path.name} has {lines} lines (limit {MAX_FILE_LINES}). Split it by responsibility."]


def check_commented_code(path: Path) -> list[str]:
    hits = []
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if COMMENTED_CODE.match(line) and not COMMENT_ALLOWED.search(line):
            hits.append(f"  {number}: {line.strip()}")
    if not hits:
        return []
    return [f"- Possible commented-out code in {path.name} (delete it, git remembers):", *hits[:3]]


def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            command, cwd=cwd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=50,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_python(path: Path, project: Path) -> list[str]:
    if path.suffix != ".py" or not (project / "pyproject.toml").exists() or not shutil.which("uv"):
        return []
    run(["uv", "run", "--quiet", "ruff", "format", str(path)], project)
    result = run(["uv", "run", "--quiet", "ruff", "check", str(path)], project)
    if result is None or result.returncode != 1:  # 1 = lint violations; other codes = tool absent
        return []
    return [f"- ruff reported problems in {path.name}:", result.stdout.strip()[-3000:]]


def main() -> int:
    path = edited_file()
    if path is None or not is_checkable(path):
        return 0
    project = project_dir()
    problems = check_length(path, project) + check_commented_code(path) + check_python(path, project)
    if not problems:
        return 0
    print(f"Clean-code check failed after editing {path.name}. Fix before continuing:", file=sys.stderr)
    print("\n".join(problems), file=sys.stderr)
    print("Rules: .claude/rules/clean-code.md", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
