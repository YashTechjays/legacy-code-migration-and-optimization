"""Triage: each .NET project as reuse / refactor / rewrite, with measured percentages.

Unit of measure: lines. Each line inside a type is owned by the innermost method or type
around it; markup files (.aspx, .svc, .cshtml, Web.config, ...) count all their lines. A
unit's tags come from the external types it references (the sidecar's semantic mode binds
them against the real .NET Framework 4.8 reference assemblies), its type's base list and
attributes, and its file kind (an .aspx.cs code-behind is Web Forms). The most severe tag
classes the line: rewrite > refactor > reuse. Rules: lma/paths/b1_dotnet10/triage_rules.yaml.

Nothing here is estimated: every percentage is a count of lines, and the report says how
much of the code Roslyn could bind (bind coverage) so a low-confidence project is visible.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.adapters.common import overload_key
from lma.adapters.dotnet.projects import ProjectInfo
from lma.paths.b1_dotnet10.rules import SEVERITY, TriageRules

CLASSES = ("rewrite", "refactor", "reuse")
MAX_EXAMPLES = 3


@dataclass(frozen=True)
class Thresholds:
    rewrite_pct: float = 50.0  # rewrite share at or above this: the project is a rewrite
    reuse_max_pct: float = 5.0  # refactor + rewrite share below this: the project is reuse
    min_bind: float = 0.9  # bind coverage below this: low confidence


@dataclass
class Reason:
    tag: str
    cls: str
    lines: int = 0
    units: int = 0
    examples: list[str] = field(default_factory=list)
    replacement: str = ""


@dataclass
class ProjectTriage:
    name: str
    path: str
    project_type: str
    tfm: str | None
    lines: dict[str, int]
    pct: dict[str, float]
    bucket: str
    needs_human: bool
    human_reasons: list[str]
    human_notes: list[str]
    reasons: list[Reason]
    bound: int
    unbound: int
    bind_coverage: float | None
    compile_errors: int
    confidence: str
    confidence_notes: list[str]
    missing_packages: list[str]
    errors: list[str]
    function_tags: dict[str, list[str]]

    @property
    def total_lines(self) -> int:
        return sum(self.lines.values())

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def bucket_for(pct: dict[str, float], total: int, th: Thresholds) -> str:
    if total == 0:
        return "no-code"
    if pct["rewrite"] >= th.rewrite_pct:
        return "rewrite"
    if pct["rewrite"] + pct["refactor"] < th.reuse_max_pct:
        return "reuse"
    return "refactor"


def _pct(lines: dict[str, int]) -> dict[str, float]:
    total = sum(lines.values())
    return {c: (round(100.0 * lines[c] / total, 1) if total else 0.0) for c in CLASSES}


def _count_lines(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0


@dataclass
class _Unit:
    path: str
    a: int
    b: int
    tags: frozenset[str]
    kind: str  # type | method


def triage_projects(
    repo: str,
    root: Path,
    projects: list[ProjectInfo],
    semantic: dict[str, Any],
    rules: TriageRules,
    th: Thresholds,
    *,
    missing_packages: dict[str, list[str]] | None = None,
    portable: Callable[[str], bool | None] = lambda _pkg: None,
) -> list[ProjectTriage]:
    """One ProjectTriage per project, in the order given."""
    external: dict[str, dict[str, Any]] = semantic.get("external", {})
    by_name = {p["name"]: p for p in semantic.get("projects", [])}
    cache: dict[str, tuple[str | None, str]] = {}

    def tags_of(types: list[str]) -> set[str]:
        out = set()
        for full in types:
            if full not in cache:
                c = rules.classify_type(full, external.get(full, {}), portable)
                cache[full] = (c.tag, c.replacement)
            tag = cache[full][0]
            if tag:
                out.add(tag)
        return out

    return [
        _one(
            repo,
            root,
            p,
            by_name.get(p.name),
            rules,
            th,
            tags_of,
            (missing_packages or {}).get(p.name, []),
        )
        for p in projects
    ]


def _one(
    repo: str,
    root: Path,
    p: ProjectInfo,
    sp: dict[str, Any] | None,
    rules: TriageRules,
    th: Thresholds,
    tags_of: Callable[[list[str]], set[str]],
    missing: list[str],
) -> ProjectTriage:
    lines = dict.fromkeys(CLASSES, 0)
    reasons: dict[str, Reason] = {}
    function_tags: dict[str, set[str]] = {}
    units: list[_Unit] = []
    for t in (sp or {}).get("types", []):
        fk = rules.file_kind(t["path"])
        ftags = {fk.tag} if fk and fk.tag else set()
        decl = tags_of(t["decl_ext"])
        units.append(
            _Unit(
                t["path"],
                t["line_start"],
                t["line_end"],
                frozenset(decl | tags_of(t["member_ext"]) | ftags),
                "type",
            )
        )
        for m in t["methods"]:
            tags = tags_of(m["ext"]) | decl | ftags
            fid = f"Function:{overload_key(repo, t['name'], m['signature'])}"  # the overload
            function_tags.setdefault(fid, set()).update(tags)
            units.append(
                _Unit(t["path"], m["line_start"], m["line_end"], frozenset(tags), "method")
            )

    def note(tag: str, n: int, where: str, unit_count: int = 1) -> None:
        r = reasons.setdefault(
            tag, Reason(tag, rules.cls_of(tag), replacement=rules.replacements.get(tag, ""))
        )
        r.lines += n
        r.units += unit_count
        if where not in r.examples:
            r.examples.append(where)

    # innermost unit owns the line: assign big spans first, smaller ones overwrite
    by_file: dict[str, list[_Unit]] = {}
    for u in units:
        by_file.setdefault(u.path, []).append(u)
    for path in sorted(by_file):
        owner: dict[int, _Unit] = {}
        for u in sorted(by_file[path], key=lambda u: (-(u.b - u.a), u.kind != "type", u.a)):
            for line in range(u.a, u.b + 1):
                owner[line] = u
        owned: dict[int, int] = {}
        for u in owner.values():
            owned[id(u)] = owned.get(id(u), 0) + 1
        for u in sorted({id(u): u for u in owner.values()}.values(), key=lambda u: u.a):
            n = owned[id(u)]
            cls = max((rules.cls_of(t) for t in u.tags), key=SEVERITY.__getitem__, default="reuse")
            lines[cls] += n
            for tag in sorted(u.tags):
                note(tag, n, f"{u.path}:L{u.a}")
    for c in p.content:
        k = rules.markup_kind(c)
        if k is None:
            continue
        n = _count_lines(root / c)
        lines[k.cls] += n
        if k.tag:
            note(k.tag, n, f"{c}:L1")

    for r in reasons.values():
        r.examples = sorted(r.examples, key=_example_key)[:MAX_EXAMPLES]
    human = {r.tag.split(":", 1)[0] for r in reasons.values() if rules.needs_human(r.tag)}
    notes = []
    for ref in p.references:
        if ref.kind == "binary":
            human.add("binary-reference")
            notes.append(
                f"binary-only reference {ref.name} ({ref.path}"
                f"{', not in the repo' if not ref.exists else ''})"
            )
    for com in p.com_references:
        human.add("com-interop")
        notes.append(f"COM reference {com}")

    bound = int((sp or {}).get("bound", 0))
    unbound = int((sp or {}).get("unbound", 0))
    cover = round(bound / (bound + unbound), 4) if bound + unbound else None
    conf_notes = []
    if sp is None:
        conf_notes.append("no semantic data for this project")
    if cover is not None and cover < th.min_bind:
        conf_notes.append(f"bind coverage {cover:.1%} < {th.min_bind:.0%}")
    if missing:
        conf_notes.append(f"{len(missing)} package(s) not compiled against: {', '.join(missing)}")
    if sp is not None and sp.get("missing_files"):
        conf_notes.append(f"{len(sp['missing_files'])} listed file(s) missing")
    if sp is not None and sp.get("missing_project_refs"):
        conf_notes.append(
            f"project reference(s) not compiled: {', '.join(sp['missing_project_refs'])}"
        )
    if sp is not None and sp.get("missing_references"):
        conf_notes.append(f"{len(sp['missing_references'])} reference DLL(s) not found")
    pct = _pct(lines)
    return ProjectTriage(
        name=p.name,
        path=p.path,
        project_type=p.project_type,
        tfm=p.tfm,
        lines=lines,
        pct=pct,
        bucket=bucket_for(pct, sum(lines.values()), th),
        needs_human=bool(human),
        human_reasons=sorted(human),
        human_notes=notes,
        reasons=sorted(reasons.values(), key=lambda r: (-SEVERITY[r.cls], -r.lines, r.tag)),
        bound=bound,
        unbound=unbound,
        bind_coverage=cover,
        compile_errors=int((sp or {}).get("errors", 0)),
        confidence="low" if conf_notes else "high",
        confidence_notes=conf_notes,
        missing_packages=list(missing),
        errors=list(p.errors),
        function_tags={k: sorted(v) for k, v in sorted(function_tags.items())},
    )


def _example_key(e: str) -> tuple[str, int]:
    path, _, line = e.rpartition(":L")
    return path, int(line) if line.isdigit() else 0


def summarise(triages: list[ProjectTriage]) -> dict[str, Any]:
    """Solution totals: projects per bucket and lines per class, as counts and shares."""
    buckets: dict[str, int] = {}
    for t in triages:
        buckets[t.bucket] = buckets.get(t.bucket, 0) + 1
    lines = {c: sum(t.lines[c] for t in triages) for c in CLASSES}
    n = len(triages)
    return {
        "projects": n,
        "buckets": dict(sorted(buckets.items())),
        "buckets_pct": {b: round(100.0 * k / n, 1) for b, k in sorted(buckets.items())}
        if n
        else {},
        "lines": lines,
        "lines_pct": _pct(lines),
        "needs_human": sum(t.needs_human for t in triages),
        "low_confidence": sum(t.confidence == "low" for t in triages),
    }
