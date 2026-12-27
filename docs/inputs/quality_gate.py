"""Stop hook. Runs when the agent is about to finish its turn.

If lint or tests fail, prints the failure to stderr and exits 2: the agent must
keep working instead of declaring "done". Stdlib only; launched through `uv run`.

Commands come from .claude/quality-commands (one per line, `#` comments allowed;
prefix a line with `test:` to mark it as a test command), else are auto-detected.

Safeguards:
  - loop guard: if a continuation was already forced this turn, the agent may stop;
  - nothing changed in git: nothing to verify;
  - TDD red phase: when only test files changed, `test:` commands are skipped.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

Command = tuple[str, str]  # (kind, shell command), kind is "lint" or "test"
PYTEST_NO_TESTS_COLLECTED = 5
NOT_INSTALLED_MARKERS = ("Failed to spawn", "No such file or directory", "not found")


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def already_continued() -> bool:
    try:
        return bool(json.load(sys.stdin).get("stop_hook_active", False))
    except (ValueError, AttributeError):
        return False


def changed_files(project: Path) -> list[str] | None:
    """Changed paths from git, or None when this is not a git repository."""
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain", "-uall"], cwd=project, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return [line[3:].split(" -> ")[-1].strip('"') for line in out.stdout.splitlines()]


def is_test_path(path: str) -> bool:
    parts = Path(path).parts
    name = parts[-1] if parts else ""
    return "tests" in parts or name.startswith("test_") or "_test." in name or ".test." in name


def parse_commands_file(file: Path) -> list[Command]:
    commands = []
    for raw in file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        kind, _, rest = line.partition(":")
        commands.append(("test", rest.strip()) if kind == "test" and rest else ("lint", line))
    return commands


def detect_commands(project: Path) -> list[Command]:
    if (project / "pyproject.toml").exists() and shutil.which("uv"):
        return [("lint", "uv run ruff check ."), ("test", "uv run pytest -q")]
    if (project / "package.json").exists():
        scripts = (project / "package.json").read_text(encoding="utf-8")
        return [(k, f"npm run {n} --silent") for k, n in (("lint", "lint"), ("test", "test")) if f'"{n}"' in scripts]
    if (project / "go.mod").exists():
        return [("lint", "go vet ./..."), ("test", "go test ./...")]
    return []


def load_commands(project: Path) -> list[Command]:
    file = project / ".claude" / "quality-commands"
    return parse_commands_file(file) if file.exists() else detect_commands(project)


def run_command(command: str, project: Path) -> str | None:
    """Return a failure report, or None when the command passed or its tool is not installed yet."""
    try:
        done = subprocess.run(
            command, shell=True, cwd=project, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=240,
        )
    except subprocess.TimeoutExpired:
        return f"$ {command}\ntimed out after 240 s"
    output = (done.stdout + done.stderr).strip()
    if done.returncode in (0, PYTEST_NO_TESTS_COLLECTED):
        return None
    if any(marker in output for marker in NOT_INSTALLED_MARKERS) and done.returncode in (2, 126, 127):
        return None
    return f"$ {command}\n" + "\n".join(output.splitlines()[-40:])


def main() -> int:
    if already_continued():
        return 0
    project = project_dir()
    changed = changed_files(project)
    if changed is not None and not changed:
        return 0
    red_phase = bool(changed) and all(is_test_path(p) for p in changed)
    commands = [c for kind, c in load_commands(project) if not (red_phase and kind == "test")]
    failures = [r for r in (run_command(c, project) for c in commands) if r]
    if not failures:
        return 0
    print("Quality gate failed. Do not finish yet: fix the failures below, then re-run.", file=sys.stderr)
    print("\n\n".join(failures), file=sys.stderr)
    print("Rules: .claude/rules/clean-code.md (tests must pass before a task is done).", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
