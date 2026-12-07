"""Semantic analysis of one .NET repo: projects -> compile plan -> sidecar (cached).

Shared by triage (lma/planning) and graph verification (lma/graph/verify). The result is
cached per repo commit and plan under <workspace>/<project>/.lma/, so a second command on
the same commit does not re-run Roslyn. Local repos (no commit) are never cached.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.adapters.dotnet.projects import ProjectInfo, load_projects, parse_solution, semantic_plan
from lma.adapters.dotnet.sidecar import default_image, image_id, run_semantic
from lma.ingest.inventory import commit_sha
from lma.ingest.manifest import GitSource, Manifest, RepoSpec
from lma.ingest.nuget import is_portable, package_dir


@dataclass
class DotnetAnalysis:
    repo: str
    root: Path
    sha: str | None
    solution: str | None
    projects: list[ProjectInfo]
    semantic: dict[str, Any]
    missing_packages: dict[str, list[str]]
    packages_dir: Path | None
    cached: bool = False
    notes: list[str] = field(default_factory=list)

    def portable(self, package: str) -> bool | None:
        """'Id/Version' -> ships a .NET 10-compatible build? None if not restored."""
        if self.packages_dir is None or "/" not in package:
            return None
        pkg_id, version = package.split("/", 1)
        d = package_dir(self.packages_dir, pkg_id, version)
        return is_portable(d) if d is not None else None


def packages_dir_for(manifest: Manifest) -> Path:
    return manifest.workspace_root / manifest.project / "packages"


def dotnet_repos(manifest: Manifest, repo: str | None = None) -> list[RepoSpec]:
    specs = [
        r for r in manifest.repos if r.language == "dotnet" and (repo is None or r.name == repo)
    ]
    if not specs:
        raise ValueError(f"no .NET repo{f' named {repo!r}' if repo else ''} in the manifest")
    return specs


def cache_path(
    manifest: Manifest, repo: str, sha: str | None, plan: dict[str, Any], image: str | None
) -> Path | None:
    """Cache file for one repo commit, compile plan and sidecar image; None if any is
    unknown (a rebuilt sidecar must not be answered from an older image's output)."""
    if not sha or not image:
        return None
    key = json.dumps({"plan": plan, "image": image}, sort_keys=True)
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    return (
        manifest.workspace_root
        / manifest.project
        / ".lma"
        / f"semantic-{repo}-{sha[:12]}-{digest}.json"
    )


def analyse_repo(
    manifest: Manifest,
    spec: RepoSpec,
    solution: str | None = None,
    image: str | None = None,
    use_cache: bool = True,
) -> DotnetAnalysis:
    image = image or default_image()
    root = manifest.repo_root(spec)
    only = parse_solution(root, solution) if solution else None
    projects = load_projects(root, only)
    pdir = packages_dir_for(manifest)
    packages = pdir if pdir.is_dir() else None
    pr = semantic_plan(projects, src_root="/src", packages_dir=packages)
    sha = commit_sha(root)
    notes = []
    if packages is None and any(p.packages for p in projects):
        notes.append("NuGet packages not restored: run `lma fetch <target> --packages`")
    cache = (
        cache_path(manifest, spec.name, sha, pr.plan, image_id(image))
        if use_cache and isinstance(spec.source, GitSource)
        else None
    )  # local trees change: no cache
    if cache is not None and cache.is_file():
        data = json.loads(cache.read_text())
        return DotnetAnalysis(
            spec.name,
            root,
            sha,
            solution,
            projects,
            data,
            pr.missing_packages,
            packages,
            cached=True,
            notes=notes,
        )
    data = run_semantic(root, pr.plan, packages, image)
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data))
    return DotnetAnalysis(
        spec.name, root, sha, solution, projects, data, pr.missing_packages, packages, notes=notes
    )
