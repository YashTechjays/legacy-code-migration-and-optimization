"""Work units for Mode A (.NET -> .NET 10): one unit per project, leaves first.

A unit is the unit of work and of recovery: it is migrated in its own worktree, on its own
branch, and merged into the migration branch only when its checks have run. A unit whose
triage needs a human (Web Forms, server WCF, Remoting, COM, binary-only references) is
gated: the agent never migrates it until a person approves it (CLAUDE.md "Do not").
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from lma.adapters.dotnet.projects import ProjectInfo
from lma.planning.triage import ProjectTriage

_SLUG = re.compile(r"[^a-z0-9]+")
TEST_REFS = ("nunit", "xunit", "mstest", "microsoft.visualstudio.qualitytools")


def slug(name: str) -> str:
    return _SLUG.sub("-", name.lower()).strip("-") or "unit"


@dataclass
class Unit:
    id: str  # repo-relative .csproj path: stable across runs
    name: str
    repo: str
    path: str
    dir: str  # project folder (repo-relative)
    kind: str  # project type from the csproj (mvc, library, test, ...)
    deps: list[str] = field(default_factory=list)  # unit ids this one references
    files: list[str] = field(default_factory=list)
    content: list[str] = field(default_factory=list)
    is_test: bool = False
    gate: str | None = None  # "human" when it must wait for a person
    gate_reasons: list[str] = field(default_factory=list)
    bucket: str | None = None
    pct: dict[str, float] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    order: int = 0
    cycle: bool = False  # part of a project-reference cycle (MSBuild forbids it; flagged)

    @property
    def slug(self) -> str:
        return slug(self.name)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_test_project(p: ProjectInfo) -> bool:
    if p.project_type == "test":
        return True
    ids = {r.name.lower() for r in p.references} | {k.id.lower() for k in p.packages}
    return any(i.startswith(TEST_REFS) for i in ids)


def plan_units(
    repo: str,
    projects: list[ProjectInfo],
    triage: list[ProjectTriage] | None = None,
    extra_gates: dict[str, list[str]] | None = None,
) -> list[Unit]:
    """Units in dependency order (a unit comes after every unit it references; ties by
    name). References to projects outside the plan are dropped from `deps` (they are not
    units here); the triage already flags them as a confidence problem."""
    by_path = {p.path: p for p in projects}
    tri = {t.path: t for t in triage or []}
    units: dict[str, Unit] = {}
    for p in projects:
        t = tri.get(p.path)
        reasons = sorted(
            set(t.human_reasons if t else []) | set((extra_gates or {}).get(p.path, []))
        )
        units[p.path] = Unit(
            id=p.path,
            name=p.name,
            repo=repo,
            path=p.path,
            dir=posixpath.dirname(p.path),
            kind=p.project_type,
            deps=sorted(r for r in p.project_refs if r in by_path),
            files=list(p.files),
            content=list(p.content),
            is_test=is_test_project(p),
            gate="human" if reasons else None,
            gate_reasons=reasons,
            bucket=t.bucket if t else None,
            pct=dict(t.pct) if t else {},
            tags=[r.tag for r in t.reasons] if t else [],
        )
    order: list[Unit] = []
    done: set[str] = set()
    pending = sorted(units.values(), key=lambda u: (u.name.lower(), u.id))
    while pending:
        ready = next((u for u in pending if all(d in done for d in u.deps)), None)
        if ready is None:  # a reference cycle: take the first and flag it
            ready = pending[0]
            ready.cycle = True
        ready.order = len(order)
        order.append(ready)
        done.add(ready.id)
        pending.remove(ready)
    return order


def blocked_by(unit: Unit, status: dict[str, str]) -> list[str]:
    """Dependencies that are not migrated yet (a unit builds against migrated deps)."""
    ok = {"verified", "compiles", "approved-migrated", "needs-review"}
    return [d for d in unit.deps if status.get(d) not in ok]
