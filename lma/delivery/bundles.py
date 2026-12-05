"""PR bundles: one small, reversible change per unit (Mode A) or endpoint (Mode B).

Each bundle = change.patch + PR.md (what changed, the evidence ladder, what a reviewer
must look at, how to roll back) + evidence.json. Only `verified` units are ready; units
that compile but lack proof (compiles, needs-review) become DRAFT bundles that say so;
failed / gated / blocked / pending units are not delivered and are listed as such.

`check_series` proves the bundles are what they claim: applied in order on the base they
reproduce the migrated tree exactly, and reverted in reverse order they give the base
back. A bundle that fails either check is reported, never hidden."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.delivery.routes import Route
from lma.migrate.catchup import PORTED, _is_schema
from lma.migrate.workspace import CUTOFF, MIGRATION, MigrationWorkspace, git, git_ok

READY = {"verified"}
DRAFT = {"compiles", "needs-review"}
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


@dataclass
class Bundle:
    n: int
    slug: str
    title: str
    unit: str
    status: str
    draft: bool
    paths: list[str]  # repo paths (git pathspecs) the bundle covers
    files: list[str] = field(default_factory=list)
    depends: list[str] = field(default_factory=list)
    review: list[str] = field(default_factory=list)  # what a person must look at
    evidence: str | None = None
    dir: str = ""
    lines_added: int = 0
    lines_removed: int = 0


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _numstat(repo: Path, base: str, target: str, paths: list[str]) -> tuple[list[str], int, int]:
    files, add, rem = [], 0, 0
    for ln in git(["diff", "--numstat", base, target, "--", *paths], repo).splitlines():
        a, r, f = ln.split("\t", 2)
        files.append(f)
        add += int(a) if a.isdigit() else 0
        rem += int(r) if r.isdigit() else 0
    return files, add, rem


def _empty_commit(repo: Path) -> str:
    return git(["commit-tree", EMPTY_TREE, "-m", "lma: empty base"], repo).strip()


def check_series(
    repo: Path, base: str, target: str, patches: list[tuple[str, Path]], paths: list[str]
) -> dict[str, Any]:
    """Apply the patches in order on `base` (fresh worktree), compare with `target` for
    `paths`, then revert them in reverse order and compare with `base`."""
    res: dict[str, Any] = {"applies": [], "reverts": [], "reproduces": False, "revert_ok": False}
    base = git(["rev-parse", base], repo).strip()  # refs resolve in `repo`, not the worktree
    target = git(["rev-parse", target], repo).strip()
    tmp = Path(tempfile.mkdtemp(prefix="lma-series-"))
    wt = tmp / "wt"
    try:
        git(["worktree", "add", "-f", "--detach", str(wt), base], repo)
        for name, p in patches:
            ok = git_ok(["apply", "--index", "--whitespace=nowarn", str(p)], wt)
            res["applies"].append({"bundle": name, "ok": ok})
        rest = git(["diff", "--cached", "--stat", target, "--", *paths], wt, check=False)
        res["reproduces"] = all(a["ok"] for a in res["applies"]) and not rest.strip()
        res["difference"] = rest[-1500:]
        for name, p in reversed(patches):
            ok = git_ok(["apply", "-R", "--index", "--whitespace=nowarn", str(p)], wt)
            res["reverts"].append({"bundle": name, "ok": ok})
        back = git(["diff", "--cached", "--stat", base], wt, check=False)
        res["revert_ok"] = all(r["ok"] for r in res["reverts"]) and not back.strip()
    finally:
        git(["worktree", "remove", "--force", str(wt)], repo, check=False)
        git(["worktree", "prune"], repo, check=False)
        shutil.rmtree(tmp, ignore_errors=True)
    res["ok"] = res["reproduces"] and res["revert_ok"]
    return res


def _write(out: Path, b: Bundle, patch: str, pr: str, evidence: dict[str, Any] | None) -> Path:
    d = out / f"{b.n:02d}-{b.slug}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    (d / "change.patch").write_text(patch)
    (d / "PR.md").write_text(pr)
    if evidence is not None:
        (d / "evidence.json").write_text(json.dumps(evidence, indent=1, default=str))
    b.dir = str(d)
    return d / "change.patch"


def _pr(b: Bundle, intro: str, evidence_md: str | None, rollback: str) -> str:
    head = "DRAFT: " if b.draft else ""
    out = [
        f"# {head}{b.title}",
        "",
        intro,
        "",
        f"- Status from the checks: **{b.status}**"
        + (" (not proven: draft until a person signs it off)" if b.draft else ""),
        f"- Size: {len(b.files)} file(s), +{b.lines_added} / -{b.lines_removed} lines",
    ]
    if b.depends:
        out.append(f"- Merge after: {', '.join(b.depends)}")
    if b.review:
        out += ["", "## A person must review", ""] + [f"- {r}" for r in b.review]
    out += ["", "## Files", ""] + [f"- `{f}`" for f in b.files[:200]]
    out += ["", "## Rollback", "", rollback]
    if evidence_md:
        out += ["", "---", "", evidence_md]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------- Mode A
def modea_bundles(
    ws: MigrationWorkspace, out: Path, jobs: list[Any] | None = None
) -> dict[str, Any]:
    """`jobs`: the job table rows; units with no evidence (gated, blocked, pending) are
    listed as not delivered from them."""
    mirror = ws.mirror
    # the legacy commit the migrated CODE matches: a PR must not mix legacy changes in
    base_ref = PORTED if git_ok(["rev-parse", "--verify", PORTED], mirror) else CUTOFF
    base = git(["rev-parse", base_ref], mirror).strip()
    target = ws.head()
    evs = []
    for p in sorted(ws.evidence_dir().glob("*.json")):
        ev = json.loads(p.read_text())
        if ev.get("kind") == "unit-evidence":
            evs.append((ev, p))
    evs.sort(key=lambda e: e[0]["unit"].get("order", 0))
    by_id = {e["unit"]["id"]: e for e, _ in evs}
    bundles: list[Bundle] = []
    not_delivered: list[dict[str, Any]] = []
    patches: list[tuple[str, Path]] = []
    covered: list[str] = []
    unit_dirs = [ws.rel(e["unit"]["dir"]) for e, _ in evs if e["unit"].get("dir")]
    all_changed = git(["diff", "--name-only", base, target], mirror).split()
    outside = [
        f for f in all_changed if not any(f.startswith(d.rstrip("/") + "/") for d in unit_dirs)
    ]
    shared = [f for f in outside if not _is_schema(f)]
    pending_schema = [f for f in outside if _is_schema(f)]
    n = 0
    if shared:
        n += 1
        b = Bundle(
            n,
            "shared",
            "Migration: shared files (solution, build props)",
            "(shared)",
            "n/a",
            True,
            shared,
            review=["files outside any project folder"],
        )
        b.files, b.lines_added, b.lines_removed = _numstat(mirror, base, target, shared)
        patch = git(["diff", "--binary", base, target, "--", *shared], mirror)
        patches.append(
            (
                b.slug,
                _write(
                    out,
                    b,
                    patch,
                    _pr(
                        b,
                        "Changes outside any project folder.",
                        None,
                        "Revert this PR (or `git apply -R change.patch`).",
                    ),
                    None,
                ),
            )
        )
        covered += shared
        bundles.append(b)
    for ev, p in evs:
        u = ev["unit"]
        status = ev["status"]
        if status not in READY | DRAFT:
            not_delivered.append(
                {
                    "unit": u["name"],
                    "status": status,
                    "why": ev.get("stop_reason") or ", ".join(u.get("gate_reasons") or []),
                }
            )
            continue
        path = ws.rel(u["dir"]) if u.get("dir") else ws.rel(u["path"])
        files, add, rem = _numstat(mirror, base, target, [path])
        if not files:
            continue
        n += 1
        review = [f"guard: {g}" for g in ev.get("guards", {}).get("fired", [])]
        if status != "verified":
            missing = [
                r for r in ev["ladder"] if r["n"] in (1, 2) and not (r["ran"] and r["passed"])
            ]
            review += [f"rung {r['n']} not proven: {r['detail']}" for r in missing]
        if ev.get("approved_by"):
            review.append(f"gated unit approved for the agent by {ev['approved_by']}")
        deps = [by_id[d]["unit"]["name"] for d in u.get("deps", []) if d in by_id]
        b = Bundle(
            n,
            _slug(u["name"]),
            f"Migrate {u['name']} to .NET 10 (B1)",
            u["name"],
            status,
            status not in READY,
            [path],
            files,
            deps,
            review,
            str(p),
            lines_added=add,
            lines_removed=rem,
        )
        patch = git(["diff", "--binary", base, target, "--", path], mirror)
        md = p.with_suffix(".md")
        pr = _pr(
            b,
            f"`{u['path']}` ({u['kind']}), migrated on `{MIGRATION}` from legacy "
            f"`{base[:12]}` (`{base_ref}`).",
            md.read_text() if md.is_file() else None,
            "Revert this PR (`git revert -m 1 <merge>`), or `git apply -R change.patch`. "
            "Units that depend on this one must be reverted first.",
        )
        patches.append((b.slug, _write(out, b, patch, pr, ev)))
        covered.append(path)
        bundles.append(b)
    with_evidence = {e["unit"]["id"] for e, _ in evs}
    not_delivered += [
        {"unit": j.name, "status": j.status, "why": j.detail}
        for j in jobs or []
        if j.unit not in with_evidence
    ]
    not_delivered += [
        {
            "unit": f,
            "status": "schema change",
            "why": "waits for a person (lma catchup --accept-schema after review); "
            "never delivered by the agent",
        }
        for f in pending_schema
    ]
    check = check_series(mirror, base, target, patches, covered) if patches else {"ok": True}
    return {
        "mode": "A",
        "base": base,
        "base_ref": base_ref,
        "target": target,
        "bundles": [asdict(b) for b in bundles],
        "not_delivered": not_delivered,
        "series_check": check,
    }


# ---------------------------------------------------------------------------- Mode B
def _route_files(app: Path, route: str) -> list[str]:
    hits = []
    for p in sorted((app / "app" / "routes").glob("*.py")):
        if re.search(r"""["']""" + re.escape(route) + r"""/?["']""", p.read_text(errors="replace")):
            hits.append(p.relative_to(app).as_posix())
    return hits


def modeb_bundles(app: Path, routes: list[Route], out: Path) -> dict[str, Any]:
    target = git(["rev-parse", "HEAD"], app).strip()
    base = _empty_commit(app)
    tracked = git(["ls-files"], app).split()
    owned: dict[str, str] = {}
    for r in routes:
        if r.upstream == "migrated":
            for f in _route_files(app, r.route):
                owned[f] = r.route
    all_route_files = {f for r in routes for f in _route_files(app, r.route)}
    # the service skeleton and shared helpers; route modules of undelivered endpoints stay out
    base_files = [f for f in tracked if f not in all_route_files]
    bundles: list[Bundle] = []
    patches: list[tuple[str, Path]] = []
    not_delivered = []
    b = Bundle(
        1,
        "service",
        "New FastAPI service: skeleton and shared modules (B3)",
        "(service)",
        "n/a",
        False,
        base_files,
    )
    b.files, b.lines_added, b.lines_removed = _numstat(app, EMPTY_TREE, target, base_files)
    patch = git(["diff", "--binary", EMPTY_TREE, target, "--", *base_files], app)
    patches.append(
        (
            b.slug,
            _write(
                out,
                b,
                patch,
                _pr(
                    b,
                    "The new service with no endpoint routed to it yet: deploying it changes "
                    "nothing "
                    "for users (the proxy still sends every request to legacy).",
                    None,
                    "Undeploy the service; no traffic reaches it until an endpoint PR is merged.",
                ),
                None,
            ),
        )
    )
    bundles.append(b)
    n = 1
    for r in routes:
        if r.upstream != "migrated":
            not_delivered.append({"unit": r.route, "status": r.status, "why": "not verified"})
            continue
        files = [f for f, rt in owned.items() if rt == r.route]
        if not files:
            not_delivered.append(
                {
                    "unit": r.route,
                    "status": r.status,
                    "why": "no route module found in the output repo",
                }
            )
            continue
        n += 1
        ev = json.loads(Path(r.evidence).read_text()) if r.evidence else None
        fs, add, rem = _numstat(app, EMPTY_TREE, target, files)
        b = Bundle(
            n,
            _slug(r.route),
            f"Route {r.route} to the new service (B3, strangler)",
            r.route,
            r.status,
            False,
            files,
            fs,
            ["service"],
            [],
            r.evidence,
            lines_added=add,
            lines_removed=rem,
        )
        patch = git(["diff", "--binary", EMPTY_TREE, target, "--", *files], app)
        md = Path(r.evidence).with_suffix(".md") if r.evidence else None
        pr = _pr(
            b,
            f"Legacy `{r.script}` -> FastAPI. Routing: add to the proxy\n\n```nginx\n"
            f"location ~ {r.location} {{ proxy_pass http://lma_migrated; }}\n```",
            md.read_text() if md and md.is_file() else None,
            "Delete the `location` block above: traffic for this endpoint goes back to "
            "legacy at once (the database is shared and unchanged). Then revert this PR.",
        )
        patches.append((b.slug, _write(out, b, patch, pr, ev)))
        bundles.append(b)
    covered = [f for bb in bundles for f in bb.paths]
    check = check_series(app, base, target, patches, covered)
    return {
        "mode": "B",
        "base": "empty repo",
        "target": target,
        "bundles": [asdict(x) for x in bundles],
        "not_delivered": not_delivered,
        "series_check": check,
    }
