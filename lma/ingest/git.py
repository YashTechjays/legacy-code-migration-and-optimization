"""Git connector: shallow, pinned, read-only clones of manifest repos into the workspace.

`lma fetch <dir>` clones every `source: {type: git}` repo once into
`<workspace_root>/<project>/<name>@<ref>`. Repos that share a URL and ref (e.g. a storefront
and its admin panel living in one git repo, picked out with `subdir`) share one clone.
Ingest never writes to a clone; it only reads it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from lma.ingest.manifest import GitSource, Manifest

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
GIT_TIMEOUT_S = 600


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class FetchResult:
    url: str
    ref: str
    path: Path
    commit_sha: str
    cloned: bool  # False: the clone was already there


def clone_dir(workspace_root: Path, project: str, src: GitSource) -> Path:
    name = src.url.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]
    leaf = f"{_SAFE.sub('_', name)}@{_SAFE.sub('_', src.ref)}"
    return workspace_root / _SAFE.sub("_", project) / leaf


def _git(args: list[str], cwd: Path | None = None) -> str:
    try:
        out = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GitError(f"git {args[0]} failed: {e}") from e
    if out.returncode != 0:
        raise GitError(f"git {args[0]} failed: {out.stderr.strip()[:400]}")
    return out.stdout.strip()


def fetch_repos(manifest: Manifest) -> list[FetchResult]:
    """Clone each distinct (url, ref) once. Existing clones are left as they are."""
    results: list[FetchResult] = []
    seen: set[tuple[str, str]] = set()
    for spec in manifest.repos:
        src = spec.source
        if not isinstance(src, GitSource) or (src.url, src.ref) in seen:
            continue
        seen.add((src.url, src.ref))
        dest = clone_dir(manifest.workspace_root, manifest.project, src)
        cloned = False
        if not (dest / ".git").exists():
            tmp = dest.with_name(dest.name + ".partial")
            if tmp.exists():  # left over from an interrupted fetch
                shutil.rmtree(tmp)
            tmp.mkdir(parents=True)
            _git(["init", "-q"], tmp)
            _git(["remote", "add", "origin", "--", src.url], tmp)
            depth = [] if src.history == "full" else ["--depth", "1"]
            _git(["fetch", "-q", *depth, "origin", "--", src.ref], tmp)
            _git(["checkout", "-q", "--detach", "FETCH_HEAD"], tmp)
            tmp.rename(dest)
            cloned = True
        elif src.history == "full" and _git(["rev-parse", "--is-shallow-repository"],
                                            dest) == "true":  # fmt: skip
            _git(["fetch", "-q", "--unshallow", "origin", "--", src.ref], dest)  # history only
        sha = _git(["rev-parse", "HEAD"], dest)
        if src.commit and not sha.startswith(src.commit):
            raise GitError(f"{src.url}@{src.ref} is {sha[:12]}, manifest pins {src.commit[:12]}")
        results.append(FetchResult(src.url, src.ref, dest, sha, cloned))
    return results
