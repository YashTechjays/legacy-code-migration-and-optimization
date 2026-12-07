"""F1 (PHP templates / jQuery -> React + TypeScript) for one repo: spec, record, port,
build, UI parity, evidence. The page is the work unit.

Per page:
1. spec from the graph and the source (lma/frontend/spec.py). Web Forms / Razor pages
   get a spec and a port, but no recording: their legacy runtime needs the Windows host.
2. record on the legacy runtime (resolved PHP image) against the base data: the schema
   files' own rows when they have any (an installer's sample data), else the Mode B
   synthetic seed; plus an optional operator fixture. The base view is recorded twice
   first: a page that differs between two identical visits is gated (non-deterministic).
3. cases from the recorded page: the base view, query values, form interactions, and
   hidden data variants (database text shown on the page renamed / dropped, numbers
   bumped); every case recorded on the legacy page on its own data.
4. the agent writes the port into a separate output repo; it sees the VISIBLE cases only.
5. our checks: tsc --noEmit + vite build (rung 1), UI parity on every case incl. hidden
   ones (rung 6), guards (jQuery kept, hard-coded data, overfitting, writes from the page
   data API, toolchain files changed, text addressed to an AI in the legacy files).
6. evidence per page, screenshots of the base view (legacy, port, diff) next to it.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from lma.envresolver.resolve import resolve_repo
from lma.frontend.prompts import F1_VERSION
from lma.frontend.skeleton import changed_fixed, init_output_repo
from lma.frontend.spec import (
    DataVariant,
    ScreenSpec,
    UiCase,
    backend_status,
    build_screen_spec,
    data_variants,
    make_cases,
    pages,
    visible_values,
)
from lma.frontend.stack import UiStack, check_ui, image_present
from lma.frontend.tools import F1Tools
from lma.gateway.injection import scan_files, untrusted_guard
from lma.graph.build import build_project
from lma.ingest.manifest import Manifest
from lma.migrate.worker import FixResult, FixTask, FixWorker
from lma.migrate.workspace import git
from lma.modeb.harness import init_sql
from lma.modeb.spec import SEED_N, seed_rows, table_columns
from lma.verification.evidence import write_evidence
from lma.verification.ladder import DEFAULT_NOT_RUN, Ladder, status_for
from lma.verification.review import ReviewOutcome
from lma.verification.ui_parity import DEFAULT_SHOT_THRESHOLD, compare_all, rung6_detail

Log = Callable[[str, dict[str, Any]], None]
REQUIRED = (1, 6)  # builds + type-checks, UI parity
PATH_NAME = "F1 PHP templates / jQuery -> React + TypeScript"
WINDOWS_REASON = (
    "not run: needs the Windows host (the legacy page runs only on IIS / .NET Framework; "
    "the Windows VM is decided but not provisioned, D25)"
)
_TEXT_TYPES = ("VARCHAR", "CHAR", "TEXT", "TINYTEXT", "MEDIUMTEXT", "LONGTEXT")
_NUM_TYPES = ("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE")
_LEGACY_TEXT = {".php", ".inc", ".html", ".htm", ".js", ".tpl", ".phtml", ".aspx", ".ascx",
                ".master", ".cshtml", ".cs", ".vb", ".txt", ".xml", ".json", ".ini"}  # fmt: skip


@dataclass
class F1Config:
    max_attempts: int = 2
    max_turns: int = 80
    unit_budget_usd: float = 3.0
    run_budget_usd: float = 8.0
    only: set[str] | None = None  # routes
    shot_threshold: float = DEFAULT_SHOT_THRESHOLD
    overlays: dict[str, Path] = field(default_factory=dict)  # repo-relative -> stand-in file
    data_fixture: Path | None = None  # operator SQL on top of the base data
    database: str | None = None  # database name the legacy code connects to
    output: Path | None = None  # output repo (default workspaces/<project>/f1/<repo>-react)


@dataclass
class PageOutcome:
    route: str
    status: str
    detail: str
    evidence: str | None = None
    attempts: int = 0
    cost_usd: float = 0.0
    parity: dict[str, Any] = field(default_factory=dict)


def f1_dir(m: Manifest) -> Path:
    return (m.workspace_root / m.project / "f1").resolve()


def _has_rows(sql: str) -> bool:
    return re.search(r"^\s*INSERT\s+INTO", sql, re.I | re.M) is not None


def _group(cases: list[UiCase]) -> list[tuple[str, list[UiCase]]]:
    out: dict[str, list[UiCase]] = {}
    for c in cases:
        out.setdefault(c.variant, []).append(c)
    return list(out.items())


class F1Harness:
    """Records the legacy page and replays the port, both on the same data variant."""

    def __init__(
        self,
        m: Manifest,
        work: Path,
        stack: UiStack,
        *,
        database: str,
        image: str | None,
        src: Path,
        env: dict[str, str],
        overlays: dict[str, Path],
        fixture: Path | None,
        shot_threshold: float,
    ) -> None:
        self.m, self.work, self.stack = m, work, stack
        self.database, self.image, self.src, self.env = database, image, src, env
        self.overlays, self.fixture, self.shot_threshold = overlays, fixture, shot_threshold
        self.variants: dict[str, DataVariant] = {}
        self.current: str | None = None
        self.base_sql = ""
        self.base_kind = ""
        self.sql_sources: list[str] = []
        self.cols: dict[str, list[tuple[str, str]]] = {}

    def start(self) -> None:
        self.work.mkdir(parents=True, exist_ok=True)
        sql, self.sql_sources = init_sql(self.m)
        schema = "\n".join(
            self.m.resolve(f).read_text(encoding="utf-8")
            for db in self.m.databases
            for f in db.schema_files
        )
        self.cols = table_columns(schema)
        if _has_rows(schema):
            self.base_sql = sql
            self.base_kind = "the schema files' own rows (installer sample data)"
        else:
            self.base_sql = sql + "\n" + ";\n".join(seed_rows(self.cols, SEED_N)) + ";\n"
            self.base_kind = f"synthetic seed ({SEED_N} rows per table, Mode B seed)"
        if self.fixture is not None:
            self.base_sql += "\n" + self.fixture.read_text(encoding="utf-8") + "\n"
            self.base_kind += f" + fixture {self.fixture.name}"
        (self.work / "init.sql").write_text(sql)
        self.stack.start_db(self.database, self.work / "init.sql")

    def use(self, variant: str) -> None:
        if self.current == variant:
            return
        v = self.variants.get(variant)
        extra = "\n" + ";\n".join(v.sql) + ";\n" if v else ""
        self.stack.reset_db(self.database, self.base_sql + extra)
        self.current = variant

    def query(self, sql: str) -> list[list[str]]:
        self.use("base")
        return self.stack.query(self.database, sql)

    def text_values(self) -> dict[tuple[str, str], list[str]]:
        stmts = [
            f"SELECT '{t}', '{c}', `{c}` FROM `{t}` WHERE CHAR_LENGTH(`{c}`) BETWEEN 4 AND 200 "  # noqa: S608
            f"GROUP BY `{c}` LIMIT 300;"
            for t, cols in self.cols.items()
            for c, typ in cols
            if typ.upper().startswith(_TEXT_TYPES)
        ]
        out: dict[tuple[str, str], list[str]] = {}
        if not stmts:
            return out
        self.use("base")
        for row in self.stack.query(self.database, "\n".join(stmts)):
            if len(row) == 3 and "\\" not in row[2]:  # escaped tabs/newlines do not round-trip
                out.setdefault((row[0], row[1]), []).append(row[2])
        return out

    def numeric_columns(self, tables: list[str]) -> list[tuple[str, str]]:
        return [
            (t, c)
            for t in tables
            for c, typ in self.cols.get(t, [])
            if typ.upper().startswith(_NUM_TYPES)
        ]

    def _side(
        self,
        spec: ScreenSpec,
        cases: list[UiCase],
        tag: str,
        start: Callable[[str, Path], str],
        base_url: str,
        baselines: dict[str, Path] | None,
    ) -> tuple[list[dict[str, Any]], dict[str, Path], str]:
        results: list[dict[str, Any]] = []
        dirs: dict[str, Path] = {}
        logs = ""
        for variant, group in _group(cases):
            self.use(variant)
            work = self.work / f"{tag}-{spec.slug}-{variant}"
            if work.exists():
                shutil.rmtree(work)
            app = start(variant, work)
            try:
                caps = self.stack.browse(
                    app,
                    work,
                    base_url,
                    [asdict(c) for c in group],
                    baseline=(baselines or {}).get(variant),
                )
            finally:
                err = work / "app" / "php-errors.log"
                logs += err.read_text(errors="replace")[-2000:] if err.exists() else ""
                if tag.startswith("port"):
                    logs += self.stack.logs(app)[-1500:]
                self.stack.stop_app(app)
            by_id = {c.id: c for c in group}
            for cap in caps:
                c = by_id[cap["id"]]
                cap.update(hidden=c.hidden, variant=variant, why=c.why, steps=c.steps)
            results += caps
            dirs[variant] = work / "out"
        return results, dirs, logs

    def record(
        self,
        spec: ScreenSpec,
        cases: list[UiCase],
        tag: str = "rec",
        baselines: dict[str, Path] | None = None,
    ) -> dict[str, Any]:
        if self.image is None:
            raise ValueError(f"{spec.repo}: no legacy runtime image to record on")

        def start(_variant: str, work: Path) -> str:
            return self.stack.start_legacy(
                str(self.image), self.src, {spec.pattern: spec.script}, self.env,
                work / "app", self.overlays,
            )  # fmt: skip

        res, dirs, logs = self._side(spec, cases, tag, start, "http://127.0.0.1:8000", baselines)
        return {"results": res, "dirs": dirs, "php_errors": logs[-4000:], "image": self.image}

    def replay(
        self, spec: ScreenSpec, out: Path, recording: dict[str, Any], hidden: bool
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """(build check, parity report). Hidden cases only if `hidden`."""
        chk = check_ui(out, self.work / f"build-{spec.slug}")
        if not chk["ok"]:
            return chk, {"error": "does not type-check or build", "log": chk["log"][-1500:]}
        cases = [c for c in spec.cases if hidden or not c.hidden]
        dist = Path(chk["dist"])

        def start(_variant: str, _work: Path) -> str:
            return self.stack.start_port(out, dist, self.database)

        try:
            got, _, logs = self._side(
                spec, cases, "port", start, "http://127.0.0.1:8001", recording["dirs"]
            )
        finally:
            self.use("base")
        rec = [r for r in recording["results"] if hidden or not r.get("hidden")]
        rep = compare_all(rec, got, shot_threshold=self.shot_threshold)
        rep["console_errors"] = {
            g["id"]: g["console_errors"] for g in got if g.get("console_errors")
        }
        rep["logs"] = logs[-2500:]
        rep["port_dirs"] = {}
        return chk, rep


# ------------------------------------------------------------------ spec for the agent
def _assets(html: str) -> list[str]:
    found = re.findall(r"""(?:href|src)=["']([^"'#?]+\.(?:css|png|gif|jpe?g|svg|ico|webp))""", html)
    return sorted({re.sub(r"^https?://[^/]+/", "", a).lstrip("/") for a in found})[:80]


def visible_spec(spec: ScreenSpec, recording: dict[str, Any] | None) -> dict[str, Any]:
    d = spec.as_dict()
    for k in ("variants", "data_values"):
        d.pop(k, None)  # hidden data variants never reach the agent
    d["cases"] = [c for c in d["cases"] if not c["hidden"]]
    if recording:
        caps = [r for r in recording["results"] if not r.get("hidden")]
        d["recorded"] = [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "why",
                    "steps",
                    "status",
                    "title",
                    "text",
                    "forms",
                    "links",
                    "interaction",
                )
            }
            for r in caps
        ]
        base = next((r for r in caps if r["id"] == "base"), None)
        d["assets_used"] = _assets(str(base.get("html") or "")) if base else []
        d["note"] = (
            "Recorded in Chromium (1280x900) on the legacy runtime; read_recording shows the "
            "DOM after the legacy scripts ran. Hidden cases (other data, other inputs) are "
            "checked after you finish."
        )
    else:
        d["note"] = "No recording: the legacy page needs the Windows host."
    return d


# ------------------------------------------------------------------ guards
def _port_text(out: Path) -> dict[str, str]:
    files = [out / "index.html", *sorted((out / "src").rglob("*"))]
    return {
        str(p.relative_to(out)): p.read_text(errors="replace")
        for p in files
        if p.is_file() and p.suffix in (".ts", ".tsx", ".css", ".json", ".html")
    }


def legacy_text(root: Path) -> str:
    parts = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in _LEGACY_TEXT and ".git" not in p.parts:
            try:
                parts.append(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n".join(parts)


def code_strings(src: str) -> str:
    """The string literals a Python module can execute (docstrings and comments left out),
    so SQL described in a docstring is not mistaken for SQL the module runs."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return src
    docs: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        first = body[0] if isinstance(body, list) and body else None
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
            docs.add(id(first.value))
    return "\n".join(
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
    )


_COMMENTS = re.compile(r"/\*.*?\*/|<!--.*?-->|(?<![:\"'`])//[^\n]*", re.S)
_JQ_USE = re.compile(
    r"<script\b[^>]*jquery"  # a jQuery script tag
    r"|\b(?:from|import|require\s*\()\s*['\"`][^'\"`]*jquery"  # an import of jQuery
    r"|\bjQuery\s*[.(]"  # jQuery( / jQuery.fn
    r"|(?<![\w$])\$\s*\(\s*(?:['\"`]|document\b|window\b|this\b|function\b)"  # $("sel")
    r"|(?<![\w$])\$\.(?:ajax|get|post|getJSON|each|fn|extend)\b",
    re.I,
)


def jquery_uses(port: dict[str, str]) -> list[str]:
    """Files of the port that still load or call jQuery. Comments do not count, and nor
    does CSS: a jQuery UI theme stylesheet copied for visual parity is not jQuery."""
    return [
        f
        for f, t in port.items()
        if not f.endswith(".css") and _JQ_USE.search(_COMMENTS.sub("", t))
    ]


def guards(spec: ScreenSpec, out: Path, rep: dict[str, Any], legacy_corpus: str) -> list[str]:
    fired: list[str] = []
    port = _port_text(out)
    jq = jquery_uses(port)
    if jq:
        fired.append(f"the port still references jQuery ({', '.join(jq[:3])})")
    for h in spec.data_values:
        v = h["value"]
        if v not in legacy_corpus:
            where = [f for f, t in port.items() if v in t]
            if where:
                fired.append(
                    f"database value {v!r} ({h['table']}.{h['column']}) is hard-coded in "
                    f"{', '.join(where[:3])}"
                )
    if rep.get("hidden_failed") and not rep.get("visible_failed"):
        fired.append(
            f"passes the visible cases but fails hidden ones {rep['hidden_failed']}: overfit"
        )
    py = "\n".join(
        code_strings(p.read_text(errors="replace"))
        for p in (out / "server" / "routes").rglob("*.py")
    )
    if re.search(r"\b(INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM|REPLACE\s+INTO)\b", py, re.I):
        fired.append("the page data API writes to the database: a person checks it (rung 4 "
                     "is not run for F1)")  # fmt: skip
    changed = changed_fixed(out)
    if changed:
        fired.append(f"toolchain files changed: {', '.join(changed)}")
    if spec.needs_windows:
        fired.append(
            f"{'Web Forms' if spec.source_kind == 'webforms' else 'Razor'} page: a person "
            "reviews every port (CLAUDE.md); UI parity needs the Windows host"
        )
    return fired


# ------------------------------------------------------------------ the page loop
def _commit(root: Path, msg: str) -> str | None:
    git(["add", "-A"], root)
    if not git(["status", "--porcelain"], root).strip():
        return None
    git(["commit", "-q", "-m", msg], root)
    return git(["rev-parse", "HEAD"], root).strip()


def _copy_screens(
    rec: dict[str, Any] | None, rep: dict[str, Any], dest: Path, slug: str
) -> dict[str, str]:
    out: dict[str, str] = {}
    if not rec or "base" not in rec.get("dirs", {}):
        return out
    dest.mkdir(parents=True, exist_ok=True)
    pairs = {
        "legacy": rec["dirs"]["base"] / "shots" / "base.png",
        "port": rep.get("_port_base"),
        "diff": rep.get("_port_diff"),
    }
    for k, p in pairs.items():
        if p and Path(p).is_file():
            target = dest / f"{slug}-{k}.png"
            shutil.copyfile(p, target)
            out[k] = str(target)
    return out


async def migrate_page(
    spec: ScreenSpec,
    *,
    harness: F1Harness | None,
    recording: dict[str, Any] | None,
    legacy_root: Path,
    out: Path,
    worker: FixWorker | None,
    cfg: F1Config,
    spent: list[float],
    evidence_dir: Path,
    log: Log,
    legacy_corpus: str,
    notes: list[str],
) -> PageOutcome:
    vis = visible_spec(spec, recording)
    work = harness.work if harness else out.parent / "f1-work"

    def build() -> dict[str, Any]:
        return check_ui(out, work / f"build-{spec.slug}")

    def replay_visible() -> dict[str, Any]:
        if harness is None or recording is None:
            return {"error": "no replay: the legacy page cannot be recorded (Windows host)"}
        chk, rep = harness.replay(spec, out, recording, hidden=False)
        if not chk["ok"]:
            return {"error": "check failed", "log": chk["log"][-1500:]}
        if rep.get("passed") == rep.get("total"):
            rep.pop("logs", None)
        return rep

    caps = {r["id"]: r for r in (recording or {}).get("results", []) if not r.get("hidden")}
    tools = F1Tools(
        legacy=legacy_root,
        out=out,
        spec=vis,
        captures=caps,
        check=build,
        replay=replay_visible,
        query=harness.query if harness else None,
        on_call=lambda c: log("tool", {"unit": spec.route, **c}),
    )

    def full_check() -> tuple[dict[str, Any], dict[str, Any]]:
        if harness is None or recording is None:
            chk = build()
            return chk, {"error": "not recorded"}
        return harness.replay(spec, out, recording, hidden=True)

    def score(chk: dict[str, Any], rep: dict[str, Any]) -> int:
        if not chk["ok"]:
            return 10_000
        if recording is None:
            return 0  # nothing more to check without the legacy runtime
        if rep.get("error"):
            return 5_000
        return int(rep["total"] - rep["passed"])

    chk, rep = full_check()
    attempts: list[dict[str, Any]] = []
    stop, cost, n = "", 0.0, 0
    prev: FixResult | None = None

    def ported() -> bool:
        reg = out / "src" / "pages" / "index.ts"
        return reg.is_file() and f'"{spec.route}"' in reg.read_text(errors="replace")

    while score(chk, rep) > 0 or (recording is None and not ported() and n == 0):
        if worker is None:
            stop = "no worker configured (the existing port was checked as is)"
            break
        if n >= cfg.max_attempts:
            stop = f"attempt cap reached ({cfg.max_attempts})"
            break
        budget = min(cfg.unit_budget_usd - cost, cfg.run_budget_usd - spent[0])
        if budget <= 0.05:
            stop = f"budget exhausted (page ${cost:.2f}, run ${spent[0]:.2f})"
            break
        n += 1
        before = score(chk, rep)
        ctx: dict[str, Any] = {
            "visible": sum(not c.hidden for c in spec.cases),
            "hidden": sum(c.hidden for c in spec.cases),
        }
        if recording is None:
            ctx["no_recording"] = True
        if n > 1:
            vis_fail = [c for c in rep.get("cases", []) if not c["hidden"] and not c["ok"]]
            ctx["failures"] = vis_fail[:8] or rep.get("error") or chk.get("log")
            if rep.get("hidden_failed"):
                ctx.setdefault("notes", []).append(
                    f"{len(rep['hidden_failed'])} hidden case(s) failed: make the page general "
                    "(data from the API, every branch of the template), not tuned to the "
                    "visible cases"
                )
        if prev is not None:
            ctx["previous"] = prev.error or prev.summary
        task = FixTask(
            project=spec.project,
            unit_name=spec.route,
            unit_path=spec.script,
            kind=spec.repo,
            goal="f1",
            attempt=n,
            context=ctx,
            max_turns=cfg.max_turns,
            budget_usd=round(budget, 2),
        )
        log("attempt_start", {"unit": spec.route, "n": n, "score": before})
        prev = await worker.fix(task, tools)
        cost += prev.cost_usd
        spent[0] += prev.cost_usd
        _commit(out, f"agent: {spec.route} (attempt {n})\n\n{prev.summary[:2000]}")
        chk, rep = full_check()
        attempts.append(
            {"n": n, "errors_before": before, "errors_after": score(chk, rep),
             "turns": prev.turns, "tool_calls": prev.tool_calls, "cost_usd": prev.cost_usd,
             "seconds": prev.seconds, "model": prev.model, "error": prev.error,
             "summary": prev.summary}
        )  # fmt: skip
        log("attempt_end", {"unit": spec.route, "n": n, "score": score(chk, rep),
                            "cost_usd": prev.cost_usd})  # fmt: skip
        if score(chk, rep) > 0 and score(chk, rep) >= before and n > 1:
            stop = f"no progress in attempt {n}"
            break

    ladder = Ladder.new()
    ladder.record(
        1,
        chk["ok"],
        "tsc --noEmit (strict) and vite build pass"
        if chk["ok"]
        else f"{'tsc' if not chk.get('tsc_ok') else 'vite build'} failed: {chk['log'][-300:]}",
    )
    ladder.skip(2, "the legacy page has no UI tests")
    ladder.skip(3, "F1 compares rendered screens (rung 6); backend responses are Mode B's rung 3")
    ladder.skip(4, "F1 changes no database code path; form posts go to the legacy actions")
    ladder.skip(5, DEFAULT_NOT_RUN[5])
    if recording is None:
        ladder.skip(6, WINDOWS_REASON)
    elif chk["ok"] and not rep.get("error"):
        ladder.record(6, rep["passed"] == rep["total"], rung6_detail(rep))
    else:
        ladder.skip(6, f"not replayed: {rep.get('error') or 'does not build'}")
    ladder.skip(7, "no frontend performance baseline")
    fired = guards(spec, out, rep if not rep.get("error") else {}, legacy_corpus)
    untrusted = scan_files(legacy_root, spec.files)
    if untrusted:
        fired.append(untrusted_guard(untrusted))
    status = status_for(ladder, fired, REQUIRED)
    if spec.needs_windows and status == "compiles":
        status = "needs-review"
    commit = git(["rev-parse", "HEAD"], out).strip()
    if recording is not None and not rep.get("error"):
        pbase = harness.work / f"port-{spec.slug}-base" / "out" / "shots" if harness else None
        if pbase:
            rep["_port_base"] = str(pbase / "base.png")
            rep["_port_diff"] = str(pbase / "base.diff.png")
    screens = _copy_screens(recording, rep, evidence_dir / "screens", spec.slug)
    parity = {k: v for k, v in rep.items() if k not in ("logs", "_port_base", "_port_diff",
                                                         "port_dirs")}  # fmt: skip
    ev = {
        "kind": "unit-evidence",
        "project": spec.project,
        "path": PATH_NAME,
        "unit": {"name": spec.route, "repo": spec.repo, "path": spec.script, "kind": "page"},
        "cutoff": "",
        "branch": "main (output repo)",
        "commit": commit,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": status,
        "prompt_version": F1_VERSION,
        "ladder": ladder.as_list(),
        "guards": {"fired": fired, "methods_legacy": 0, "methods_migrated": 0},
        "review": ReviewOutcome(False, reason=DEFAULT_NOT_RUN[5]).as_dict(),
        "untrusted_text": untrusted,
        "deterministic": {
            "changes": [],
            "notes": [
                f"source {spec.source_kind}; files {spec.files[:8]}; reads {spec.reads}; "
                f"writes {spec.writes}; inputs {spec.inputs}",
                f"markup from source: {len(spec.markup.get('forms', []))} form(s), "
                f"{len(spec.markup.get('links', []))} link(s), {len(spec.behaviours)} "
                "behaviour(s) (jQuery / inline handlers)",
                *notes,
                *spec.notes,
            ],
            "missing": spec.unsupported,
        },
        "attempts": attempts,
        "stop_reason": stop,
        "build": {"ok": chk["ok"], "errors": [], "warnings": [], "log": chk.get("log", "")[-1500:]},
        "tests": None,
        "changed_files": git(["ls-files", "src", "server/routes", "index.html"], out).split(),
        "ui_parity": parity,
        "screens": screens,
        "cases": [asdict(c) for c in spec.cases],
        "variants": [asdict(v) for v in spec.variants],
        "data_values": spec.data_values,
        "form_targets": spec.form_targets,
        "recording": {
            "image": (recording or {}).get("image"),
            "cases": len((recording or {}).get("results", [])),
            "php_errors": (recording or {}).get("php_errors", "")[-1000:],
        },
    }
    jpath, _ = write_evidence(evidence_dir, spec.slug, ev)
    rungs = ", ".join(
        f"rung {r.n} {'passed' if r.passed else 'FAILED'}" for r in ladder.rungs if r.ran
    )
    r6 = ladder.rung(6)
    if status == "failed":
        detail = "; ".join(x for x in (stop, r6.detail if r6.ran else rungs) if x)
    else:
        detail = "; ".join(fired) or rungs
    log("unit_end", {"unit": spec.route, "status": status, "attempts": n,
                     "cost_usd": round(cost, 4)})  # fmt: skip
    return PageOutcome(spec.route, status, detail, str(jpath), n, round(cost, 4), parity)


def _prepare_cases(
    spec: ScreenSpec, harness: F1Harness, log: Log
) -> tuple[dict[str, Any] | None, list[str]]:
    """Probe the base view twice (determinism), derive variants and cases, record all.
    Returns (recording, notes); recording None means the page is gated."""
    notes: list[str] = [f"base data: {harness.base_kind}"]
    base = [UiCase("base", path=spec.route, why="the page as a first-time visitor sees it")]
    probe = harness.record(spec, base, "probe")
    cap = probe["results"][0]
    if cap.get("error") or (cap.get("status") or 0) >= 500:
        spec.unsupported.append(
            f"the legacy page did not render: {cap.get('error') or cap.get('status')}; "
            f"PHP log: {probe['php_errors'][-300:]}"
        )
        return None, notes
    again = harness.record(spec, base, "probe2", baselines=probe["dirs"])
    det = compare_all(probe["results"], again["results"], shot_threshold=harness.shot_threshold)
    if det["passed"] != det["total"]:
        why = "; ".join(det["cases"][0]["problems"])[:600]
        spec.unsupported.append(
            "the legacy page is not deterministic: two identical visits differ "
            f"({why}); pin the data with --data-fixture or review by hand"
        )
        log("unit_gated", {"unit": spec.route, "reasons": spec.unsupported[-1:]})
        return None, notes
    notes.append(
        "determinism: two identical legacy visits matched (screenshot "
        f"{det['cases'][0]['shot_ratio'] or 0:.2%})"
    )
    text = [str(x) for x in cap.get("text", [])]
    spec.data_values = visible_values(harness.text_values(), text)
    spec.variants = data_variants(spec.data_values, harness.numeric_columns(spec.reads))
    harness.variants = {v.name: v for v in spec.variants}
    harness.current = None  # variant names repeat across pages; force a reset
    if not spec.variants:
        notes.append("no database values are shown on this page and it reads no numbers: "
                     "no data variants")  # fmt: skip
    spec.cases = make_cases(spec, cap.get("forms", []))
    actions = sorted({re.sub(r"^https?://[^/]+", "", f.get("action") or "").split("?")[0]
                      for f in cap.get("forms", []) if f.get("method") == "post"})  # fmt: skip
    status = backend_status(harness.m.workspace_root, harness.m.project, actions)
    spec.form_targets = [{"action": a, "backend": status.get(a, "not migrated (legacy)")}
                         for a in actions]  # fmt: skip
    rec = harness.record(spec, spec.cases, "rec")
    base_text = next(r["text"] for r in rec["results"] if r["id"] == "base")
    for r in rec["results"]:
        if r["variant"] != "base" and r.get("text") == base_text:
            notes.append(f"data variant {r['variant']} did not change the legacy screen")
    return rec, notes


async def run_frontend(
    m: Manifest, repo: str, *, worker: FixWorker | None, cfg: F1Config, log: Log
) -> dict[str, Any]:
    rspec = next(r for r in m.repos if r.name == repo)
    root = m.repo_root(rspec)
    g, _ = build_project(m)
    found = pages(g, repo)
    specs = [
        build_screen_spec(m.project, repo, root, g, route, script, pat)
        for route, script, pat in found
        if not cfg.only or route in cfg.only
    ]
    if not specs:
        raise ValueError(f"{repo}: no page matches {sorted(cfg.only or [])}")
    base = f1_dir(m)
    out = init_output_repo(cfg.output or base / f"{repo}-react", repo)
    evidence_dir = out.parent / "evidence"  # next to the output repo it describes
    res = resolve_repo(rspec, root) if rspec.language == "php" else None
    recordable = [s for s in specs if not s.needs_windows]
    if recordable and (res is None or res.image is None):
        raise ValueError(f"{repo}: no PHP runtime resolved ({res.label if res else '-'})")
    if not image_present():
        raise ValueError("lma-ui:1 is missing: run `make ui-sidecar`")
    stack = UiStack()
    harness: F1Harness | None = None
    t0 = datetime.now(UTC)
    outcomes: list[PageOutcome] = []
    spent = [0.0]
    corpus = legacy_text(root)
    fixture_note = (
        [f"fixture {cfg.data_fixture.name} sha256 "
         f"{sha256(cfg.data_fixture.read_bytes()).hexdigest()[:16]}"]
        if cfg.data_fixture else []
    )  # fmt: skip
    overlay_note = [
        f"stand-in {rel} (sha256 {sha256(p.read_bytes()).hexdigest()[:16]})"
        for rel, p in cfg.overlays.items()
    ]
    try:
        if recordable:
            db = cfg.database or (recordable[0].database or "app")
            harness = F1Harness(
                m, base / f"run-{stack.run_id}", stack, database=db,
                image=res.image if res else None, src=root,
                env={v: "lma-stand-in" for v in (res.profile.get("env_vars", []) if res else [])},
                overlays=cfg.overlays, fixture=cfg.data_fixture,
                shot_threshold=cfg.shot_threshold,
            )  # fmt: skip
            harness.start()
        for s in specs:
            log("unit_start", {"unit": s.route, "source": s.source_kind})
            rec: dict[str, Any] | None = None
            notes = [*fixture_note, *overlay_note]
            if not s.needs_windows:
                if harness is None:
                    raise ValueError("no recording harness")
                rec, more = _prepare_cases(s, harness, log)
                notes += more
                if rec is None:
                    outcomes.append(PageOutcome(s.route, "gated", "; ".join(s.unsupported)))
                    write_evidence(evidence_dir, s.slug, _gated_evidence(s, notes))
                    continue
                log("recorded", {"unit": s.route, "cases": len(rec["results"]),
                                 "hidden": sum(c.hidden for c in s.cases),
                                 "variants": [v.name for v in s.variants]})  # fmt: skip
                (base / "recordings").mkdir(parents=True, exist_ok=True)
                (base / "recordings" / f"{s.slug}.json").write_text(
                    json.dumps({k: v for k, v in rec.items() if k != "dirs"}, indent=1,
                               default=str)
                )  # fmt: skip
            outcomes.append(
                await migrate_page(
                    s, harness=harness if rec else None, recording=rec, legacy_root=root,
                    out=out, worker=worker, cfg=cfg, spent=spent, evidence_dir=evidence_dir,
                    log=log, legacy_corpus=corpus, notes=notes,
                )
            )  # fmt: skip
    finally:
        stack.close()
    counts: dict[str, int] = {}
    for o in outcomes:
        counts[o.status] = counts.get(o.status, 0) + 1
    return {
        "kind": "f1-run",
        "project": m.project,
        "repo": repo,
        "path": PATH_NAME,
        "runtime": {
            "image": res.image if res else None,
            "label": res.label if res else "needs the Windows host",
        },
        "base_data": harness.base_kind if harness else None,
        "output_repo": str(out),
        "output_head": git(["rev-parse", "HEAD"], out).strip(),
        "started_at": t0.isoformat(timespec="seconds"),
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "worker": {
            "backend": getattr(worker, "backend", None),
            "model": getattr(worker, "model", None),
        },
        "cost_usd": round(spent[0], 4),
        "counts": counts,
        "pages": [o.__dict__ for o in outcomes],
    }


def _gated_evidence(s: ScreenSpec, notes: list[str]) -> dict[str, Any]:
    ladder = Ladder.new()
    for n in (1, 2, 3, 4, 6, 7):
        ladder.skip(n, "page gated before the port: " + "; ".join(s.unsupported)[:200])
    return {
        "kind": "unit-evidence", "project": s.project, "path": PATH_NAME,
        "unit": {"name": s.route, "repo": s.repo, "path": s.script, "kind": "page"},
        "status": "gated", "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "prompt_version": F1_VERSION, "ladder": ladder.as_list(),
        "guards": {"fired": [], "methods_legacy": 0, "methods_migrated": 0},
        "deterministic": {"changes": [], "notes": notes, "missing": s.unsupported},
        "attempts": [], "build": {"ok": False, "errors": [], "warnings": []},
        "changed_files": [],
    }  # fmt: skip


def render_frontend(r: dict[str, Any]) -> str:
    out = [
        f"# F1 run: {r['project']} / {r['repo']}",
        "",
        f"{r['path']}. Legacy runtime {r['runtime']['image']} ({r['runtime']['label']}); base "
        f"data: {r.get('base_data')}. Output repo `{r['output_repo']}` at "
        f"`{r['output_head'][:12]}`. Worker {r['worker']['backend']} ({r['worker']['model']}), "
        f"agent cost ${r['cost_usd']:.2f}.",
        "",
        "Verified = type-checks and builds, and every case (incl. hidden ones) shows the same "
        "text, forms, links, interaction results and screenshot (within the threshold) as the "
        "legacy page; guards clean.",
        "",
        "| Page | Status | Attempts | Cost | Cases passed | Detail |",
        "|---|---|---:|---:|---:|---|",
    ]
    for p in r["pages"]:
        par = p.get("parity") or {}
        cases = f"{par['passed']}/{par['total']}" if "total" in par else "-"
        out.append(
            f"| {p['route']} | **{p['status']}** | {p['attempts']} | ${p['cost_usd']:.2f} | "
            f"{cases} | {re.sub(r'[|]', '/', str(p['detail']))[:220]} |"
        )
    return "\n".join(out) + "\n"
