"""Catch-up on legacy commits (CLAUDE.md "Moving legacy code"), Mode A.

    lma/cutoff      legacy commit migration started from (never moves)
    lma/legacy      latest legacy commit seen (moved by `sync_legacy`)
    lma/ported      legacy commit whose CODE changes are on lma/migration
    lma/caught-up   legacy commit whose code AND schema changes are dealt with

`plan` diffs lma/caught-up..lma/legacy and maps every changed file to its unit:
- not migrated yet (pending, blocked, gated, failed): the legacy change is carried over
  as is (those files are still legacy on the migration branch); no agent work.
- migrated (compiles, needs-review, verified): a catch-up unit ports just this change.
  Deterministic first: the legacy diff is 3-way applied to the migrated files; the agent
  is called only when that does not apply, or when build / tests fail afterwards. Checks
  run again (build, covering tests, guards against the NEW legacy baseline).
- verified test projects covering a ported unit are run again ("retest").
- in progress: restarted from the updated migration branch (the "rebase").
- schema changes (*.sql, EF migrations, .edmx) are never ported automatically: they go
  to a person, and stay listed (lma/caught-up does not move) until `accept_schema`
  records the person's sign-off. Code keeps flowing meanwhile (lma/ported moves).
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.ingest.git import clone_dir
from lma.ingest.manifest import GitSource, LocalSource, Manifest, RepoSpec
from lma.migrate.jobs import FINISHED, JobStore
from lma.migrate.loop import Migrator
from lma.migrate.units import Unit
from lma.migrate.workspace import CUTOFF, LEGACY, MigrationWorkspace, _copy_tree, git, git_ok

CAUGHT_UP = "lma/caught-up"
PORTED = "lma/ported"
SCHEMA_SUFFIXES = (".sql", ".edmx")
SCHEMA_DIRS = ("migrations/",)


@dataclass
class CatchupItem:
    unit: str | None  # unit id (None: a file no unit owns)
    name: str
    action: str  # carry | port | restart | retest | schema | unowned
    files: list[str] = field(default_factory=list)
    status_before: str | None = None
    outcome: str = ""


@dataclass
class CatchupPlan:
    base: str  # legacy commit the migrated code matches (lma/ported)
    head: str  # newest legacy commit
    commits: list[str] = field(default_factory=list)
    items: list[CatchupItem] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def ensure_caught_up_ref(ws: MigrationWorkspace) -> None:
    if not git_ok(["rev-parse", "--verify", CAUGHT_UP], ws.mirror):
        git(["branch", "-f", CAUGHT_UP, CUTOFF], ws.mirror)
    if not git_ok(["rev-parse", "--verify", PORTED], ws.mirror):
        git(["branch", "-f", PORTED, CAUGHT_UP], ws.mirror)


def sync_legacy(m: Manifest, spec: RepoSpec, ws: MigrationWorkspace) -> str:
    """Bring the newest legacy state onto lma/legacy. Git sources: fetch from our clone
    (refresh it with `lma fetch`). Local trees: commit the current tree on top of lma/legacy."""
    ensure_caught_up_ref(ws)
    if isinstance(spec.source, GitSource):
        clone = clone_dir(m.workspace_root, m.project, spec.source)
        git(["fetch", "-q", str(clone.resolve()), "HEAD"], ws.mirror)
        new = git(["rev-parse", "FETCH_HEAD"], ws.mirror).strip()
        if git_ok(
            ["merge-base", "--is-ancestor", git(["rev-parse", LEGACY], ws.mirror).strip(), new],
            ws.mirror,
        ):
            git(["branch", "-f", LEGACY, new], ws.mirror)
        else:
            raise RuntimeError(
                "legacy history was rewritten (not a fast-forward): a person must decide"
            )
        return new
    if not isinstance(spec.source, LocalSource):
        raise ValueError(f"unsupported source for {spec.name}")
    src = m.repo_root(spec)
    with tempfile.TemporaryDirectory() as tmp:
        wt = Path(tmp) / "legacy"
        git(["worktree", "add", "-f", "--detach", str(wt), LEGACY], ws.mirror)
        try:
            for p in wt.iterdir():
                if p.name != ".git":
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
            tmp_copy = Path(tmp) / "copy"
            _copy_tree(src, tmp_copy)
            for p in tmp_copy.iterdir():
                shutil.move(str(p), str(wt / p.name))
            git(["add", "-A"], wt)
            if git(["status", "--porcelain"], wt).strip():
                git(["commit", "-q", "-m", f"legacy update (local tree {src.name})"], wt)
            new = git(["rev-parse", "HEAD"], wt).strip()
        finally:
            git(["worktree", "remove", "--force", str(wt)], ws.mirror, check=False)
    git(["branch", "-f", LEGACY, new], ws.mirror)
    return new


def _owner(units: list[Unit], path: str) -> Unit | None:
    low = path.lower()
    for u in units:
        if low == u.path.lower() or low in {f.lower() for f in u.files + u.content}:
            return u
    best = None
    for u in units:  # a new file in the project folder belongs to that project
        d = (u.dir.rstrip("/") + "/").lower() if u.dir else ""
        if d and low.startswith(d) and (best is None or len(d) > len(best.dir)):
            best = u
    return best


def _is_schema(path: str) -> bool:
    low = path.lower()
    return low.endswith(SCHEMA_SUFFIXES) or any(f"/{d}" in f"/{low}" for d in SCHEMA_DIRS)


async def plan_catchup(
    ws: MigrationWorkspace, units: list[Unit], store: JobStore, project: str
) -> CatchupPlan:
    ensure_caught_up_ref(ws)
    base = git(["rev-parse", PORTED], ws.mirror).strip()
    schema_base = git(["rev-parse", CAUGHT_UP], ws.mirror).strip()
    head = git(["rev-parse", LEGACY], ws.mirror).strip()
    plan = CatchupPlan(base, head)
    if schema_base == head:
        return plan
    plan.commits = git(["log", "--format=%h %s", f"{base}..{head}"], ws.mirror).splitlines()
    code = git(["diff", "--name-only", base, head], ws.mirror).splitlines()
    schema = git(["diff", "--name-only", schema_base, head], ws.mirror).splitlines()
    changed = list(dict.fromkeys(f for f in [*code, *schema] if f))
    prefix = (ws.subdir.rstrip("/") + "/") if ws.subdir else ""
    jobs = {j.unit: j for j in await store.list(project)}
    groups: dict[tuple[str | None, str], CatchupItem] = {}
    for f in changed:
        if prefix and not f.startswith(prefix):
            continue
        rel = f[len(prefix) :]
        u = _owner(units, rel)
        if _is_schema(rel):
            if f not in schema:
                continue
            key: tuple[str | None, str] = (u.id if u else None, "schema")
            groups.setdefault(
                key, CatchupItem(u.id if u else None, u.name if u else "(schema)", "schema")
            )
            groups[key].files.append(rel)
            continue
        if f not in code:
            continue
        if u is None:
            groups.setdefault(
                (None, "unowned"), CatchupItem(None, "(no unit)", "unowned")
            ).files.append(rel)
            continue
        st = jobs[u.id].status if u.id in jobs else "pending"
        action = "port" if st in FINISHED else ("restart" if st == "in-progress" else "carry")
        item = groups.setdefault(
            (u.id, action), CatchupItem(u.id, u.name, action, status_before=st)
        )
        item.files.append(rel)
    order = {u.id: u.order for u in units}  # carry first, then ports leaves first
    plan.items = sorted(
        groups.values(), key=lambda i: (i.action != "carry", order.get(i.unit or "", -1), i.name)
    )
    return plan


def _legacy_patch(ws: MigrationWorkspace, base: str, head: str, files: list[str]) -> str:
    return git(["diff", "--binary", base, head, "--", *[ws.rel(f) for f in files]], ws.mirror)


def _apply(tree: Path, patch: str) -> tuple[bool, str]:
    if not patch.strip():
        return True, "empty"
    p = tree / ".lma-catchup.patch"
    p.write_text(patch)
    try:
        git(["apply", "--3way", "--whitespace=nowarn", str(p)], tree)
        return True, "applied"
    except Exception as e:
        git(["checkout", "--", "."], tree, check=False)
        return False, str(e)[-800:]
    finally:
        p.unlink(missing_ok=True)


async def run_catchup(mig: Migrator, plan: CatchupPlan) -> CatchupPlan:
    """Carry, port, restart, retest, flag. lma/ported moves when no code change failed;
    lma/caught-up also needs no schema change pending."""
    ws = mig.ws
    if not plan.items:
        return plan
    # 1. carry: one commit on the migration branch with every not-yet-migrated file
    carry = [f for i in plan.items if i.action in ("carry", "unowned") for f in i.files]
    if carry:
        tree = ws.worktree("_catchup-carry", fresh=True)
        ok, msg = _apply(tree, _legacy_patch(ws, plan.base, plan.head, carry))
        if ok:
            ws.commit(
                tree,
                f"catch-up: carry legacy {plan.base[:8]}..{plan.head[:8]} (not migrated yet)",
            )
            ws.merge("_catchup-carry", "catch-up: carry")
        for i in plan.items:
            if i.action in ("carry", "unowned"):
                i.outcome = "carried over" if ok else f"conflict: {msg[:200]}"
    # the guards and the agent's legacy view must use the NEW legacy baseline
    legacy = ws.worktrees / "_legacy"
    if legacy.exists():
        git(["worktree", "remove", "--force", str(legacy)], ws.mirror, check=False)
        shutil.rmtree(legacy, ignore_errors=True)
    git(["worktree", "prune"], ws.mirror)
    git(["worktree", "add", "-f", "--detach", str(legacy), plan.head], ws.mirror)
    mig._legacy = None
    mig._legacy_methods.clear()
    # 2. port: migrated units get the change, then the same checks
    code_failed = any(
        i.outcome.startswith("conflict") for i in plan.items if i.action in ("carry", "unowned")
    )
    for i in plan.items:
        if i.action == "schema":
            i.outcome = "schema change: a person must review it (never ported automatically)"
            continue
        if i.action == "restart":
            job = await mig.store.get(mig.project, mig.units[0].repo, str(i.unit))
            if job is not None:
                job.status, job.detail = "pending", "legacy changed while in progress: restarted"
                await mig.store.put(job)
            i.outcome = "restarted"
        if i.action not in ("port", "restart") or i.unit is None:
            continue
        u = mig.by_id[i.unit]
        patch = _legacy_patch(ws, plan.base, plan.head, i.files)
        job = await mig.port_change(u, patch, i.files, plan.head)
        i.outcome = job.status
        code_failed = code_failed or job.status == "failed"
    # 3. retest: verified test projects covering a ported unit run again (their code did
    # not change, the code under test did); their credit restores the ported unit's rung 2
    ported = {i.unit for i in plan.items if i.action in ("port", "restart")}
    jobs = {j.unit: j for j in await mig.store.list(mig.project)}
    for t in mig.units:
        if not t.is_test or t.id in ported or not ported & set(t.deps):
            continue
        if t.id not in jobs or jobs[t.id].status not in FINISHED:
            continue
        item = CatchupItem(t.id, t.name, "retest", status_before=jobs[t.id].status)
        job = await mig.port_change(t, "", [], plan.head)
        item.outcome = job.status
        code_failed = code_failed or job.status == "failed"
        plan.items.append(item)
    # covering tests may have credited a ported unit afterwards: report the final status
    for i in plan.items:
        if i.action in ("port", "retest") and i.unit is not None:
            job = await mig.store.get(mig.project, mig.units[0].repo, i.unit)
            if job is not None:
                i.outcome = job.status
    if not code_failed:
        git(["branch", "-f", PORTED, plan.head], ws.mirror)
        if not any(i.action == "schema" for i in plan.items):
            git(["branch", "-f", CAUGHT_UP, plan.head], ws.mirror)
    return plan


def accept_schema(ws: MigrationWorkspace, files: list[str], who: str) -> str | None:
    """A person reviewed the pending schema change(s): carry the scripts onto the migration
    branch as they are (the database stays the legacy one) and move lma/caught-up to
    lma/ported. Returns the commit, or None if nothing was pending."""
    ensure_caught_up_ref(ws)
    base = git(["rev-parse", CAUGHT_UP], ws.mirror).strip()
    ported = git(["rev-parse", PORTED], ws.mirror).strip()
    if base == ported or not files:
        return None
    tree = ws.worktree("_catchup-schema", fresh=True)
    ok, msg = _apply(tree, _legacy_patch(ws, base, ported, files))
    if not ok:
        raise RuntimeError(f"schema scripts do not apply: {msg[:300]}")
    sha = ws.commit(tree, f"catch-up: schema scripts reviewed by {who}: {', '.join(files)}")
    ws.merge("_catchup-schema", f"catch-up: schema reviewed by {who}")
    git(["branch", "-f", CAUGHT_UP, ported], ws.mirror)
    return sha


def render_catchup(r: dict[str, Any]) -> str:
    out = [
        f"# Catch-up {r.get('project', '')}/{r.get('repo', '')}",
        "",
        f"Legacy {str(r['base'])[:12]} .. {str(r['head'])[:12]}, "
        f"{len(r['commits'])} commit(s); agent cost ${r.get('cost_usd', 0.0):.2f}"
        + (" (plan only, nothing changed)" if r.get("plan_only") else ""),
        "",
    ]
    if not r["items"]:
        return "\n".join([*out, "Nothing to catch up."]) + "\n"
    out += ["| unit | action | status before | outcome | files |", "|---|---|---|---|---|"]
    for i in r["items"]:
        files = ", ".join(i["files"][:6]) + (" ..." if len(i["files"]) > 6 else "")
        out.append(
            f"| {i['name']} | {i['action']} | {i.get('status_before') or ''} "
            f"| {i.get('outcome') or ''} | {files} |"
        )
    return "\n".join(out) + "\n"
