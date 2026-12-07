"""Workspace manifest: one project, N repos, optional DB schema files."""

from __future__ import annotations

import base64
import binascii
import re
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
    F2 (.NET UI that stays in C#) has two targets: `ui_target: razor` (ASP.NET Core MVC
    views, the default) or `ui_target: blazor` (Blazor Web App, static SSR).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    backend: PathId | None = None
    frontend: PathId | None = None
    ui_target: Literal["razor", "blazor"] | None = None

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
        f = self.frontend
        if self.ui_target is not None and f is not None and f != PathId.F2_BLAZOR:
            raise ValueError(f"ui_target is for F2 only, not {path_info(f).code}")
        return self

    def overlay(self, override: MigrationPathSelection | None) -> MigrationPathSelection:
        if override is None:
            return self
        return MigrationPathSelection(
            backend=override.backend or self.backend,
            frontend=override.frontend or self.frontend,
            ui_target=override.ui_target or self.ui_target,
        )


class LocalSource(BaseModel):
    type: Literal["local"] = "local"
    path: str


class GitSource(BaseModel):
    """A git repo cloned (read-only) by `lma fetch` into the workspace: shallow by default,
    the whole history with `history: full` (needed for churn in hotspots)."""

    type: Literal["git"] = "git"
    url: str
    ref: str = "HEAD"  # branch, tag or commit
    commit: str | None = None  # optional pin: fetch fails if `ref` no longer points here
    subdir: str | None = None  # the repo is this folder of the clone (monorepos)
    history: Literal["shallow", "full"] = "shallow"  # full: whole history (git churn)

    @field_validator("url")
    @classmethod
    def _no_option(cls, v: str) -> str:
        if v.startswith("-"):
            raise ValueError("git url must not start with '-'")
        return v

    @field_validator("commit", mode="before")
    @classmethod
    def _hex(cls, v: object) -> object:
        if v is None:
            return v
        if not isinstance(v, str) or not re.fullmatch(r"[0-9a-fA-F]{7,40}", v):
            raise ValueError("commit must be a quoted hex sha (7-40 chars), e.g. commit: 'abc1234'")
        return v.lower()

    @field_validator("subdir")
    @classmethod
    def _relative(cls, v: str | None) -> str | None:
        if v is not None and (v.startswith("/") or ".." in Path(v).parts):
            raise ValueError(f"subdir must be a relative path inside the clone: {v!r}")
        return v


class RepoSpec(BaseModel):
    name: str
    source: LocalSource | GitSource = Field(discriminator="type")
    language: Literal["php", "dotnet", "sql", "mixed"] = "php"
    migration_path: MigrationPathSelection | None = None  # per-repo override
    exclude: list[str] = Field(default_factory=list)  # folders (relative) that are not this repo
    hosts: list[str] = Field(default_factory=list)  # hostnames it is served on (HTTP linking)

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


class SecondModelSpec(BaseModel):
    """The second model the client approved for this project (D25): rung 5 review only."""

    model: str  # provider:model, the exact id that was approved, e.g. gemini:<model id>
    approved_by: str  # who approved it; empty means not approved

    @field_validator("approved_by")
    @classmethod
    def _named(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("second_model.approved_by must name who approved the model")
        return v


class FreshnessSigner(BaseModel):
    """A client person allowed to sign the per-report freshness policy (optimization
    ladder (d) cache / (e) pre-generation). Only the public key is here; the private key
    stays with the client (`lma policy keygen` on their machine)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    public_key: str  # base64 of the raw 32-byte Ed25519 public key

    @field_validator("name")
    @classmethod
    def _named(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("freshness_signers: name must not be empty")
        return v.strip()

    @field_validator("public_key")
    @classmethod
    def _ed25519(cls, v: str) -> str:
        try:
            raw = base64.b64decode(v.strip(), validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError(f"freshness_signers: public_key is not base64 ({e})") from e
        if len(raw) != 32:
            raise ValueError("freshness_signers: public_key must be a raw 32-byte Ed25519 key")
        return v.strip()


class Manifest(BaseModel):
    project: str
    description: str = ""
    repos: list[RepoSpec]
    databases: list[DatabaseSpec] = Field(default_factory=list)
    migration_path: MigrationPathSelection | None = None  # project default
    # Homegrown DB helpers whose FIRST argument is a table name, e.g. osCommerce's
    # tep_db_perform(TABLE_ORDERS, $data) -> {tep_db_perform: W}. Explicit, never guessed.
    table_helpers: dict[str, Literal["R", "W"]] = Field(default_factory=dict)
    second_model: SecondModelSpec | None = None  # absent: rung 5 is reported "not run"
    # Client people whose Ed25519 signature approves a report's freshness policy. Empty:
    # no policy can be approved, so cache / pre-generation are never recommended.
    freshness_signers: list[FreshnessSigner] = Field(default_factory=list)
    base_dir: Path = Path(".")  # directory of the manifest file; relative paths resolve here
    workspace_root: Path = Path("./workspaces")  # where `lma fetch` puts git clones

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
        from lma.ingest.git import clone_dir  # local import: git.py imports this module

        clone = clone_dir(self.workspace_root, self.project, repo.source)
        if not (clone / ".git").exists():
            raise FileNotFoundError(
                f"repo {repo.name!r} is not fetched yet: run `lma fetch {self.base_dir}`"
            )
        root = clone / repo.source.subdir if repo.source.subdir else clone
        if not root.is_dir():
            raise FileNotFoundError(f"repo {repo.name!r}: {repo.source.subdir!r} not in clone")
        return root.resolve()

    def schema_ref(self, ref: str) -> tuple[str | None, str]:
        """`<repo>:<path>` names a file inside a repo; anything else is manifest-relative."""
        head, sep, tail = ref.partition(":")
        if sep and any(r.name == head for r in self.repos):
            return head, tail
        return None, ref

    def resolve(self, rel: str) -> Path:
        repo, path = self.schema_ref(rel)
        if repo is not None:
            spec = next(r for r in self.repos if r.name == repo)
            return (self.repo_root(spec) / path).resolve()
        return (self.base_dir / rel).resolve()


def load_manifest(path: Path, workspace_root: Path | None = None) -> Manifest:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    manifest = Manifest.model_validate(data)
    manifest.base_dir = path.parent.resolve()
    if workspace_root is not None:
        manifest.workspace_root = workspace_root.resolve()
    return manifest


def discover_manifest(root: Path, workspace_root: Path | None = None) -> Manifest:
    """`<root>/manifest.yaml` if present; else every sub-directory with PHP code is a repo
    and every ``*.sql`` file under ``<root>/db`` (or ``<root>``) is schema."""
    root = root.resolve()
    if (root / "manifest.yaml").is_file():
        return load_manifest(root / "manifest.yaml", workspace_root)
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
