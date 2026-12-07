"""The F2 workspace for one repo: its own mirror, so UI work never touches Mode A's.

    workspaces/<project>/ui/<repo>/
        mirror/          lma/migration = the base (Mode A's migration branch when it exists)
        worktrees/<slug> one per UI unit, branch lma/unit/<slug>
        run/<slug>/      the render check's copy of the build output (stand-ins applied here)
        evidence/

- Base: if `lma migrate` has run for the repo, the mirror is a clone of Mode A's mirror and
  `lma/migration` starts at Mode A's migration head (the backend is already on .NET 10);
  `lma/cutoff` is Mode A's legacy cutoff. Otherwise the mirror is made from the legacy
  source exactly like Mode A's (lma/migrate/workspace.py).
- The legacy checkout and Mode A's mirror are only read (git clone of a local path).
"""

from __future__ import annotations

from pathlib import Path

from lma.ingest.manifest import GitSource, Manifest, RepoSpec
from lma.migrate.workspace import (
    CUTOFF,
    IGNORED,
    LEGACY,
    MIGRATION,
    MigrationWorkspace,
    _copy_tree,
    _identity,
    git,
    workspace_root,
)


def ui_root(manifest: Manifest, spec: RepoSpec, area: str = "ui") -> Path:
    """`area`: "ui" for the Razor-views target, "ui-blazor" for the Blazor target (its own
    mirror, so the two F2 targets never share a migration branch)."""
    return (manifest.workspace_root / manifest.project / area / spec.name).resolve()


def mode_a_mirror(manifest: Manifest, spec: RepoSpec) -> Path | None:
    m = workspace_root(manifest, spec) / "mirror"
    return m if (m / ".git").exists() else None


def open_ui_workspace(
    manifest: Manifest, spec: RepoSpec, area: str = "ui"
) -> tuple[MigrationWorkspace, str]:
    """(workspace, base) where base says where `lma/migration` started from."""
    root = ui_root(manifest, spec, area)
    subdir = spec.source.subdir if isinstance(spec.source, GitSource) else None
    mirror = root / "mirror"
    if (mirror / ".git").exists():
        sha = git(["config", "--get", "lma.legacy-sha"], mirror, check=False).strip() or None
        base = git(["config", "--get", "lma.ui-base"], mirror, check=False).strip()
        return MigrationWorkspace(root, subdir, sha), base or "unknown"
    root.mkdir(parents=True, exist_ok=True)
    legacy_sha: str | None = None
    src_a = mode_a_mirror(manifest, spec)
    if src_a is not None:
        git(["clone", "-q", "--no-hardlinks", str(src_a), str(mirror)], root)
        head = git(["rev-parse", f"origin/{MIGRATION}"], mirror).strip()
        git(["checkout", "-q", "-B", MIGRATION, head], mirror)
        git(["branch", "-f", CUTOFF, f"origin/{CUTOFF}"], mirror)
        legacy_sha = git(["config", "--get", "lma.legacy-sha"], src_a, check=False).strip() or None
        base = f"Mode A migration branch {head[:12]} ({src_a})"
    else:  # same mirror recipe as Mode A (lma/migrate/workspace.py)
        src = manifest.repo_root(spec)
        if isinstance(spec.source, GitSource):
            from lma.ingest.git import clone_dir

            clone = clone_dir(manifest.workspace_root, manifest.project, spec.source)
            legacy_sha = git(["rev-parse", "HEAD"], clone).strip()
            git(["clone", "-q", "--no-hardlinks", str(clone.resolve()), str(mirror)], root)
            git(["checkout", "-q", "-B", MIGRATION, legacy_sha], mirror)
        else:
            _copy_tree(src, mirror)
            git(["init", "-q", "-b", MIGRATION], mirror)
            _identity(mirror)
            git(["add", "-A"], mirror)
            git(["commit", "-q", "-m", f"legacy cutoff (local tree {src.name})"], mirror)
        git(["branch", "-f", CUTOFF, MIGRATION], mirror)
        base = "legacy cutoff (no Mode A migration for this repo yet)"
    _identity(mirror)
    (mirror / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (mirror / ".git" / "info" / "exclude").write_text("\n".join(IGNORED) + "\n")
    git(["branch", "-f", LEGACY, CUTOFF], mirror)
    if legacy_sha:
        git(["config", "lma.legacy-sha", legacy_sha], mirror)
    git(["config", "lma.ui-base", base], mirror)
    return MigrationWorkspace(root, subdir, legacy_sha), base
