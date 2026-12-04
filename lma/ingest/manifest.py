"""Workspace manifest: one project, N repos, optional DB schema files."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from lma.paths import PathId, PathKind, SourceStack, parse_path_id, path_info

# Which source stacks a repo's declared language can be. "sql"/"mixed" are not checked.
_LANGUAGE_STACKS: dict[str, frozenset[SourceStack]] = {
    "php": frozenset({SourceStack.PHP}),
    "dotnet": frozenset({SourceStack.DOTNET_FRAMEWORK, SourceStack.DOTNET_MODERN}),
}


class MigrationPathSelection(BaseModel):
    """Chosen migration paths. Used after discovery; discovery itself is path-independent.

    YAML:  migration_path: {backend: B3, frontend: F1}   (codes or ids like b3_php_python)
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    backend: PathId | None = None
    frontend: PathId | None = None

    @field_validator("backend", "frontend", mode="before")
    @classmethod
    def _parse(cls, v: object) -> object:
        return parse_path_id(v) if isinstance(v, str) else v

    @model_validator(mode="after")
    def _kinds(self) -> MigrationPathSelection:
        for field_name, kind in (("backend", PathKind.BACKEND), ("frontend", PathKind.FRONTEND)):
            pid: PathId | None = getattr(self, field_name)
            if pid is not None and path_info(pid).kind != kind:
                raise ValueError(f"{path_info(pid).code} is a {path_info(pid).kind} path, "
                                 f"not a {kind} path")  # fmt: skip
        return self

    def overlay(self, override: MigrationPathSelection | None) -> MigrationPathSelection:
        if override is None:
            return self
        return MigrationPathSelection(
            backend=override.backend or self.backend,
            frontend=override.frontend or self.frontend,
        )


class LocalSource(BaseModel):
    type: Literal["local"] = "local"
    path: str


class GitSource(BaseModel):
    type: Literal["git"] = "git"
    url: str
    ref: str = "HEAD"


class RepoSpec(BaseModel):
    name: str
    source: LocalSource | GitSource = Field(discriminator="type")
    language: Literal["php", "dotnet", "sql", "mixed"] = "php"
    migration_path: MigrationPathSelection | None = None  # per-repo override

    @field_validator("name")
    @classmethod
    def _safe_name(cls, v: str) -> str:
        if not v or "/" in v or v.startswith("."):
            raise ValueError(f"invalid repo name: {v!r}")
        return v


class DatabaseSpec(BaseModel):
    name: str = "default"
    dialect: str = "mysql"
    schema_files: list[str] = Field(default_factory=list)


class Manifest(BaseModel):
    project: str
    description: str = ""
    repos: list[RepoSpec]
    databases: list[DatabaseSpec] = Field(default_factory=list)
    migration_path: MigrationPathSelection | None = None  # project default
    base_dir: Path = Path(".")  # directory of the manifest file; relative paths resolve here

    @model_validator(mode="after")
    def _paths_match_repo_languages(self) -> Manifest:
        for repo in self.repos:
            stacks = _LANGUAGE_STACKS.get(repo.language)
            if stacks is None:
                continue
            sel = self.effective_path(repo)
            for pid in (sel.backend, sel.frontend):
                if pid is not None and not (path_info(pid).source_stacks & stacks):
                    raise ValueError(
                        f"repo {repo.name!r} ({repo.language}) cannot use path "
                        f"{path_info(pid).code} ({path_info(pid).title}); set a per-repo "
                        "migration_path override"
                    )
        return self

    def effective_path(self, repo: RepoSpec) -> MigrationPathSelection:
        base = self.migration_path or MigrationPathSelection()
        return base.overlay(repo.migration_path)

    def repo_root(self, repo: RepoSpec) -> Path:
        if isinstance(repo.source, LocalSource):
            return (self.base_dir / repo.source.path).resolve()
        raise NotImplementedError("git sources: clone connector lands in Phase 2")

    def resolve(self, rel: str) -> Path:
        return (self.base_dir / rel).resolve()


def load_manifest(path: Path) -> Manifest:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    manifest = Manifest.model_validate(data)
    manifest.base_dir = path.parent.resolve()
    return manifest


def discover_manifest(root: Path) -> Manifest:
    """`<root>/manifest.yaml` if present; else every sub-directory with PHP code is a repo
    and every ``*.sql`` file under ``<root>/db`` (or ``<root>``) is schema."""
    root = root.resolve()
    if (root / "manifest.yaml").is_file():
        return load_manifest(root / "manifest.yaml")
    repos = [
        {"name": d.name, "source": {"type": "local", "path": d.name}, "language": "php"}
        for d in sorted(root.iterdir())
        if d.is_dir() and not d.name.startswith(".") and next(d.rglob("*.php"), None)
    ]
    if not repos:
        raise ValueError(f"no manifest.yaml and no PHP repos under {root}")
    schema_dir = root / "db" if (root / "db").is_dir() else root
    schema = sorted(str(p.relative_to(root)) for p in schema_dir.glob("*.sql"))
    data: dict[str, object] = {
        "project": root.name.lower().replace(" ", "-"),
        "repos": repos,
        "databases": [{"name": "default", "dialect": "mysql", "schema_files": schema}]
        if schema
        else [],
    }
    manifest = Manifest.model_validate(data)
    manifest.base_dir = root
    return manifest
