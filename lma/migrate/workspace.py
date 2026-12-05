"""The migration workspace for one repo: a mirror, a migration branch, one worktree per unit.

    workspaces/<project>/migration/<repo>/
        mirror/        git repo; main worktree on `lma/migration`
        worktrees/<unit-slug>/   one per unit, branch `lma/unit/<unit-slug>`

- The client's checkout (or our `lma fetch` clone) is only *read*: the mirror is a new
  clone of it (git sources) or a copy committed as "legacy cutoff" (local trees).
- `lma/cutoff` marks the legacy commit migration started from (CLAUDE.md "Moving legacy
  code"); `lma/legacy` tracks later legacy commits for catch-up.
- Unit branches are merged into `lma/migration` one at a time (the merge queue).
- Repo hooks never run (`core.hooksPath` is empty); commits use a local identity.
"""

from __future__ import annotations

import fcntl
import os
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from lma.ingest.git import clone_dir
from lma.ingest.manifest import GitSource, LocalSource, Manifest, RepoSpec

MIGRATION = "lma/migration"
CUTOFF = "lma/cutoff"
LEGACY = "lma/legacy"
IGNORED = ["bin/", "obj/", ".vs/", "*.user", "TestResults/", ".lma/", "packages/", "*.trx"]
_COPY_SKIP = {".git", "bin", "obj", ".vs", "packages", "node_modules", "TestResults"}
GIT_TIMEOUT_S = 600


class GitError(RuntimeError):
    pass


def git(args: list[str], cwd: Path, check: bool = True) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"}
    out = subprocess.run(  # noqa: S603 - fixed git argv, no shell
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT_S,
        env=env,
        check=False,
    )
    if check and out.returncode != 0:
        raise GitError(
            f"git {' '.join(args[:3])} failed: {(out.stderr or out.stdout).strip()[:500]}"
        )
    return out.stdout


def git_ok(args: list[str], cwd: Path) -> bool:
    try:
        git(args, cwd)
    except GitError:
        return False
    return True


@dataclass
class MigrationWorkspace:
    root: Path
    subdir: str | None  # the repo is this folder of the mirror (monorepo clones)
    legacy_sha: str | None  # commit (or None for a local tree) the cutoff came from

    @property
    def mirror(self) -> Path:
        return self.root / "mirror"

    @property
    def worktrees(self) -> Path:
        return self.root / "worktrees"

    def evidence_dir(self) -> Path:
        return self.root / "evidence"

    def repo_dir(self, tree: Path) -> Path:
        """The repo root inside a checkout (mirror or worktree)."""
        return tree / self.subdir if self.subdir else tree

    def rel(self, path: str) -> str:
        """Repo-relative path -> mirror-relative path."""
        return f"{self.subdir}/{path}" if self.subdir else path

    def cutoff(self) -> str:
        return git(["rev-parse", CUTOFF], self.mirror).strip()

    def has_commit(self, sha: str | None) -> bool:
        """The commit exists and is on the migration branch (a job row may outlive a
        deleted workspace)."""
        if not sha:
            return False
        return git_ok(["cat-file", "-e", f"{sha}^{{commit}}"], self.mirror) and git_ok(
            ["merge-base", "--is-ancestor", sha, MIGRATION], self.mirror
        )

    def head(self, ref: str = MIGRATION) -> str:
        return git(["rev-parse", ref], self.mirror).strip()

    # ------------------------------------------------------------------ units
    def worktree(self, unit_slug: str, fresh: bool = False) -> Path:
        """The unit's worktree on `lma/unit/<slug>`. `fresh`: recreate it from the
        migration branch (a retry after a crash starts clean)."""
        path = self.worktrees / unit_slug
        branch = f"lma/unit/{unit_slug}"
        if path.exists() and not fresh:
            return path
        if path.exists():
            git(["worktree", "remove", "--force", str(path)], self.mirror, check=False)
            shutil.rmtree(path, ignore_errors=True)
        git(["worktree", "prune"], self.mirror)
        self.worktrees.mkdir(parents=True, exist_ok=True)
        git(["worktree", "add", "-f", "-B", branch, str(path), MIGRATION], self.mirror)
        return path

    def legacy_checkout(self, fresh: bool = False) -> Path:
        """A detached checkout of the legacy cutoff (read-only by convention): the baseline
        for guards and the `legacy=true` view the agent reads."""
        path = self.worktrees / "_legacy"
        if path.exists() and not fresh:
            return path
        if path.exists():
            git(["worktree", "remove", "--force", str(path)], self.mirror, check=False)
            shutil.rmtree(path, ignore_errors=True)
        git(["worktree", "prune"], self.mirror)
        self.worktrees.mkdir(parents=True, exist_ok=True)
        git(["worktree", "add", "-f", "--detach", str(path), CUTOFF], self.mirror)
        return path

    def commit(self, tree: Path, message: str, paths: list[str] | None = None) -> str | None:
        """Commit changes in a worktree (only `paths`, mirror-relative, if given).
        Returns the new commit, or None if nothing changed."""
        git(["add", "-A", "--", *(paths or ["."])], tree)
        if not git(["status", "--porcelain", "--", *(paths or ["."])], tree).strip():
            return None
        git(["commit", "-q", "-m", message], tree)
        return git(["rev-parse", "HEAD"], tree).strip()

    def diff(self, tree: Path, base: str = MIGRATION, paths: list[str] | None = None) -> str:
        return git(["diff", base, "--", *(paths or ["."])], tree)

    def changed_files(self, tree: Path, base: str = MIGRATION) -> list[str]:
        out = git(["diff", "--name-only", base, "HEAD"], tree)
        return [ln for ln in out.splitlines() if ln.strip()]

    def merge(self, unit_slug: str, message: str) -> str:
        """Merge the unit branch into the migration branch (one at a time)."""
        with self._lock():
            git(["merge", "--no-ff", "-q", "-m", message, f"lma/unit/{unit_slug}"], self.mirror)
            return self.head()

    @contextmanager
    def _lock(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / ".merge.lock").open("w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)


def workspace_root(manifest: Manifest, spec: RepoSpec) -> Path:
    return (manifest.workspace_root / manifest.project / "migration" / spec.name).resolve()


def open_workspace(manifest: Manifest, spec: RepoSpec) -> MigrationWorkspace:
    """Create the mirror on first use (idempotent afterwards)."""
    root = workspace_root(manifest, spec)
    subdir = spec.source.subdir if isinstance(spec.source, GitSource) else None
    mirror = root / "mirror"
    if (mirror / ".git").exists():
        sha = git(["config", "--get", "lma.legacy-sha"], mirror, check=False).strip() or None
        return MigrationWorkspace(root, subdir, sha)
    root.mkdir(parents=True, exist_ok=True)
    legacy_sha: str | None = None
    if isinstance(spec.source, GitSource):
        clone = clone_dir(manifest.workspace_root, manifest.project, spec.source)
        if not (clone / ".git").exists():
            raise FileNotFoundError(f"{clone} is not a clone: run `lma fetch` first")
        legacy_sha = git(["rev-parse", "HEAD"], clone).strip()
        git(["clone", "-q", "--no-hardlinks", str(clone.resolve()), str(mirror)], root)
        git(["checkout", "-q", "-B", MIGRATION, legacy_sha], mirror)
    elif isinstance(spec.source, LocalSource):
        src = manifest.repo_root(spec)
        _copy_tree(src, mirror)
        git(["init", "-q", "-b", MIGRATION], mirror)
        _identity(mirror)
        git(["add", "-A"], mirror)
        git(["commit", "-q", "-m", f"legacy cutoff (local tree {src.name})"], mirror)
    _identity(mirror)
    (mirror / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (mirror / ".git" / "info" / "exclude").write_text("\n".join(IGNORED) + "\n")
    git(["branch", "-f", CUTOFF, MIGRATION], mirror)
    git(["branch", "-f", LEGACY, MIGRATION], mirror)
    if legacy_sha:
        git(["config", "lma.legacy-sha", legacy_sha], mirror)
    return MigrationWorkspace(root, subdir, legacy_sha)


def _identity(repo: Path) -> None:
    git(["config", "user.name", "lma migration agent"], repo)
    git(["config", "user.email", "lma@localhost"], repo)


def _copy_tree(src: Path, dst: Path) -> None:
    def ignore(_dir: str, names: list[str]) -> set[str]:
        return {n for n in names if n in _COPY_SKIP}

    shutil.copytree(src, dst, ignore=ignore, symlinks=True)
