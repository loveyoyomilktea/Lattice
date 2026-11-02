from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = (
    "/root/nt-v2-market-maker",
    "/etc/trading-prod",
    "/srv/nt-microstructure-maker",
)
EXCLUDED_DIRS = {".git", "target", ".venv-"}
TEXT_SUFFIXES = {".py", ".rs", ".toml", ".json", ".md", ".yaml", ".yml", ".sh"}


def tracked_and_untracked() -> list[Path]:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [ROOT / line for line in result.stdout.splitlines() if line]


def main() -> int:
    violations: list[str] = []
    for path in tracked_and_untracked():
        if path == Path(__file__).resolve():
            continue
        if any(part == excluded or part.startswith(excluded) for part in path.relative_to(ROOT).parts for excluded in EXCLUDED_DIRS):
            continue
        if path.is_symlink():
            target = path.resolve()
            if ROOT not in target.parents and target != ROOT:
                violations.append(f"symlink_outside_project:{path}->{target}")
            continue
        if path.suffix not in TEXT_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for token in FORBIDDEN:
            if token in text:
                violations.append(f"forbidden_reference:{path}:{token}")
    if violations:
        for violation in violations:
            print(violation, file=sys.stderr)
        return 1
    print("self_containment_guard=PASS")
    print(f"project_root={ROOT}")
    print("old_project_runtime_references=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
