"""Git churn per file: commits that touched it and lines added / deleted.

Read-only (`git log --numstat`). A shallow clone has no history, so its churn is reported as
not measured (never as zero). Author names and emails are not read.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

GIT_TIMEOUT_S = 900
_REC = "\x1e"


@dataclass
class FileChurn:
    commits: int = 0
    added: int = 0
    deleted: int = 0
    last: int = 0  # unix time of the latest commit

    @property
    def lines(self) -> int:
        return self.added + self.deleted


@dataclass
class Churn:
    measured: bool
    reason: str  # why not measured, or the window used
    files: dict[str, FileChurn]
    commits: int = 0


def parse_numstat(text: str, prefix: str = "") -> tuple[dict[str, FileChurn], int]:
    """`git log --numstat --format=<RS>%H%x09%at` output -> per-file churn (paths made
    relative to `prefix`; files outside it are skipped) and the number of commits."""
    pre = prefix.strip("/")
    pre = pre + "/" if pre else ""
    out: dict[str, FileChurn] = {}
    commits = 0
    for rec in text.split(_REC):
        lines = [ln for ln in rec.splitlines() if ln.strip()]
        if not lines:
            continue
        commits += 1
        _, _, ts = lines[0].partition("\t")
        when = int(ts) if ts.strip().isdigit() else 0
        for ln in lines[1:]:
            parts = ln.split("\t")
            if len(parts) != 3:
                continue
            add, dele, path = parts
            if not path.startswith(pre):
                continue
            fc = out.setdefault(path[len(pre) :], FileChurn())
            fc.commits += 1
            fc.added += int(add) if add.isdigit() else 0  # "-" = binary file
            fc.deleted += int(dele) if dele.isdigit() else 0
            fc.last = max(fc.last, when)
    return out, commits


def _git(args: list[str], cwd: Path) -> str:
    out = subprocess.run(  # noqa: S603 - fixed git argv, no shell
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT_S,
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {out.stderr.strip()[:300]}")
    return out.stdout


def file_churn(clone: Path, subdir: str | None = None, since: str | None = None) -> Churn:
    """Churn for the files under `subdir` of a git clone, optionally `--since` a date."""
    try:
        if _git(["rev-parse", "--is-shallow-repository"], clone).strip() == "true":
            return Churn(False, "shallow clone: no history (set history: full and re-fetch)", {})
        args = ["log", "--numstat", "--no-renames", f"--format={_REC}%H%x09%at"]
        if since:
            args.append(f"--since={since}")
        args += ["--", subdir or "."]
        files, commits = parse_numstat(_git(args, clone), subdir or "")
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        return Churn(False, f"git log failed: {e}", {})
    return Churn(True, f"since {since}" if since else "all history", files, commits)
