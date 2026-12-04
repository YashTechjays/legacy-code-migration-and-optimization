"""Workspace manifest: one project, N repos, optional DB schema files."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator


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
    base_dir: Path = Path(".")  # directory of the manifest file; relative paths resolve here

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
