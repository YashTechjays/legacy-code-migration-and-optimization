"""Mode B (B3 PHP -> FastAPI, B2 .NET -> FastAPI) for one repo: spec, record, generate,
replay, verify. What differs per legacy language sits behind a source adapter
(lma/modeb/sources): specs and cases, the legacy runtime, path facts for the evidence.

Per endpoint (the work unit):
1. spec from the graph and the source; endpoints that need what the recorder cannot
   provide yet are left `gated` with the reason.
2. record the legacy endpoint on its resolved runtime against the sandbox database
   (synthetic rows in MariaDB; for .NET Framework on the Windows host, the app's own
   SQL Server database there, lma.modeb.sqlserver).
3. the agent writes app/routes/<name>.py in the output repo (separate git repo, never the
   client's); it sees the spec and the VISIBLE cases only.
4. our checks: compile + import (rung 1), replay of ALL cases incl. hidden ones (rung 3
   responses, rung 4 database changes), a timing comparison (rung 7), guards (hard-coded
   responses, tables the spec writes but the code never touches, overfitting).
5. evidence per endpoint; the output repo gets one commit per attempt.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.gateway.injection import scan_files, untrusted_guard
from lma.graph.build import build_project
from lma.ingest.manifest import Manifest
from lma.migrate.worker import FixResult, FixTask, FixWorker
from lma.migrate.workspace import git
from lma.modeb import antiforgery
from lma.modeb.compare import mark_unstable
from lma.modeb.harness import Harness, check_python
from lma.modeb.sources import SourceAdapter, source_for
from lma.modeb.sources.php import PhpSource
from lma.modeb.spec import EndpointSpec
from lma.modeb.stack import Stack, StackError
from lma.modeb.tools import ModeBTools
from lma.verification.evidence import write_evidence
from lma.verification.ladder import DEFAULT_NOT_RUN, Ladder, status_for
from lma.verification.review import Reviewer, ReviewOutcome, apply_review
from lma.winhost.base import WindowsHost

Log = Callable[[str, dict[str, Any]], None]
_SKEL = Path(__file__).parent / "skeleton"  # helpers copied into the output repo
REQUIRED = (1, 3, 4)  # compile, recorded behaviour, database diff
_WORD = re.compile(r"[A-Za-z_]+|\d+")
_NO_TLS_CHECK = re.compile(
    r"verify\s*=\s*False|CERT_NONE|check_hostname\s*=\s*False|_create_unverified_context"
)

SKELETON = {
    "app/__init__.py": "",
    "app/routes/__init__.py": '"""One module per migrated endpoint, each exporting `router`."""\n',
    "app/db.py": '''"""Database engine: the same database the legacy app uses (DATABASE_URL)."""

import os

from sqlalchemy import create_engine

engine = create_engine(os.environ.get("DATABASE_URL", "sqlite://"), pool_pre_ping=True)
''',
    "app/main.py": '''"""FastAPI app: includes every router in app/routes (migrated endpoints)."""

import importlib
import pkgutil

from fastapi import FastAPI

from app import routes

app = FastAPI(title="migrated endpoints")
for _m in pkgutil.iter_modules(routes.__path__):
    _mod = importlib.import_module(f"app.routes.{_m.name}")
    if hasattr(_mod, "router"):
        app.include_router(_mod.router)
''',
    "app/session.py": (_SKEL / "session.py").read_text(),
    "app/mail.py": (_SKEL / "mail.py").read_text(),
    "requirements.txt": "fastapi==0.115.6\nuvicorn==0.34.0\nsqlalchemy==2.0.36\npymysql==1.1.1\n"
    "pymssql==2.3.2\nbcrypt==5.1.0\njinja2==3.1.4\n"
    "python-multipart==0.0.20\n",
}


@dataclass
class ModeBConfig:
    max_attempts: int = 3
    max_turns: int = 60
    unit_budget_usd: float = 3.0
    run_budget_usd: float = 15.0
    only: set[str] | None = None  # routes
    perf_tolerance: float = 1.5  # new p50 may be up to 1.5x legacy (+20 ms) before it flags
    changed_only: bool = False  # catch-up: skip endpoints verified on the same legacy files
    phpstan: bool = True  # PHPStan findings feed the spec and add juggling cases (D25)
    # B2 .NET Framework: the Windows host that records the legacy app (lma.winhost);
    # None = no host, .NET Framework endpoints stay gated as before
    windows_host: WindowsHost | None = None
    rector: bool = True  # Rector (dry run) upgrade findings feed the spec notes
    rector_to: str = "8.3"  # target PHP version of Rector's level sets
    trace: bool = False  # Xdebug traces of the legacy run -> runtime-confirmed graph facts
    legacy_image: str | None = None  # override the resolved legacy runtime image
    run_tag: str = ""  # prefix for this run's container / volume names


@dataclass
class EndpointOutcome:
    route: str
    status: str
    detail: str
    evidence: str | None = None
    attempts: int = 0
    cost_usd: float = 0.0
    replay: dict[str, Any] = field(default_factory=dict)


def output_repo(m: Manifest, repo: str, extra: dict[str, str] | None = None) -> Path:
    files = SKELETON | (extra or {})
    root = (m.workspace_root / m.project / "modeb" / f"{repo}-fastapi").resolve()
    if not (root / ".git").exists():
        root.mkdir(parents=True, exist_ok=True)
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        (root / ".gitignore").write_text("__pycache__/\n*.pyc\n")
        git(["init", "-q", "-b", "main"], root)
        git(["config", "user.name", "lma migration agent"], root)
        git(["config", "user.email", "lma@localhost"], root)
        git(["add", "-A"], root)
        git(["commit", "-q", "-m", f"skeleton: FastAPI target for {repo} (Mode B, B3)"], root)
    missing = [rel for rel in files if not (root / rel).exists()]
    for rel in missing:  # helpers added after this repo was created (session, mail)
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(files[rel])
    if missing:
        _commit(root, f"skeleton: add {', '.join(missing)}")
    return root


def _commit(root: Path, msg: str) -> str | None:
    git(["add", "-A"], root)
    if not git(["status", "--porcelain"], root).strip():
        return None
    git(["commit", "-q", "-m", msg], root)
    return git(["rev-parse", "HEAD"], root).strip()


def legacy_hashes(root: Path, spec: EndpointSpec) -> dict[str, str]:
    """sha256 of every legacy file the endpoint runs (script + includes)."""
    out = {}
    for f in spec.files:
        p = root / f
        out[f] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "missing"
    return out


def previous_evidence(evidence_dir: Path, slug: str) -> dict[str, Any] | None:
    p = evidence_dir / f"{slug}.json"
    if not p.is_file():
        return None
    try:
        prev: dict[str, Any] = json.loads(p.read_text())
    except json.JSONDecodeError:
        return None
    return prev


def changed_since(prev: dict[str, Any] | None, now: dict[str, str]) -> list[str] | None:
    """Legacy files changed since the last port (None: no earlier port to compare with)."""
    if not prev or "legacy_files" not in prev:
        return None
    old: dict[str, str] = prev["legacy_files"]
    return sorted(f for f in set(old) | set(now) if old.get(f) != now.get(f))


def visible_spec(spec: EndpointSpec, recording: dict[str, Any]) -> dict[str, Any]:
    d = spec.as_dict()
    d["cases"] = [c for c in d["cases"] if not c["hidden"]]
    d["recorded"] = [r for r in recording["results"] if not r.get("hidden")]
    d["seed"] = recording["seed"]
    d["tables"] = recording["tables"]
    d["note"] = (
        "Recorded on the legacy runtime against a synthetic database (reset to this seed "
        "before every case). Hidden cases exist and are checked after you finish."
    )
    contract = []
    if recording.get("db") == "mssql":
        d["note"] = (
            "Recorded on the legacy runtime against the legacy app's own SQL Server database "
            "(put back to this baseline before every case: `seed.tables` holds each table's "
            "columns and rows). Hidden cases exist and are checked after you finish."
        )
        contract.append(
            "Database: Microsoft SQL Server through SQLAlchemy (DATABASE_URL is an "
            "mssql+pymssql URL). Write T-SQL: TOP or OFFSET ... FETCH instead of LIMIT, "
            "[brackets] around names, table and column names exactly as in `seed.tables`. "
            "Ids come from the database the way the legacy code gets them (identity, sequence)."
        )
    if spec.session:
        contract.append(
            "Session: $_SESSION is the PHP session store shared with the legacy app. Use "
            "app.session.load(request) / app.session.save(request, data) (PHPSESSID cookie). "
            "Each case's `session` is the session before the request (null: no cookie); "
            "recorded `session_after` must match."
        )
    if spec.stubs:
        contract.append(
            "Other services: calls go to the same host names as in the legacy code (read the "
            "base URL from an environment variable, defaulting to the legacy value); in the "
            "sandbox they reach stubs. Recorded `outbound` lists every call (method, host, "
            "path, query, body): make the same calls in the same order."
        )
    if any(st.get("scheme") == "https" for st in spec.stubs):
        contract.append(
            "HTTPS: call the same https:// address with certificate checks ON. The sandbox "
            "trusts a throwaway CA through SSL_CERT_FILE / REQUESTS_CA_BUNDLE (httpx and "
            "urllib read them by default); never pass verify=False or an unverified context."
        )
    if spec.session and spec.credentials:
        contract.append(
            "Login: this endpoint logs users in. When it starts a session the legacy app had "
            "none for, create one: app.session.save(request, data, response) sets the "
            "PHPSESSID cookie; app.session.regenerate(request, response) is "
            "session_regenerate_id(true)."
        )
        if spec.credentials.get("hash") == "bcrypt":
            contract.append(
                "Passwords: the legacy code checks them with password_verify (bcrypt, stored "
                "as $2y$...). Use bcrypt.checkpw(password.encode(), stored.encode()); a "
                "stored value that is not a bcrypt hash is a failed login, not an error."
            )
    if spec.login:
        contract.append(
            f"Login flow: cases with `steps` first send those requests to the login endpoint "
            f"{spec.login['route']} (already ported in this app; do not change it) with one "
            "cookie jar, then this request. Every step's status, body, session and database "
            "changes are compared."
        )
    if spec.mail:
        contract.append(
            "Mail: PHP mail() becomes app.mail.send(to, subject, body). Recorded `mail` lists "
            "the messages (to, subject, body) and must match."
        )
    if spec.antiforgery:
        contract.append(antiforgery.CONTRACT)
    if spec.language != "php" and spec.response == "html":
        contract.append(
            "This is an MVC action, not a JSON API: it answers with a redirect or HTML. "
            "Reproduce the status, the Location header, the Content-Type and the body as "
            "recorded. A recorded body starting with '[ASP.NET error page]' was the "
            "runtime's own error page (an unhandled exception; the text after the marker "
            "is its title): answer with the same status and Content-Type and change "
            "nothing in the database; that body's text is not compared."
        )
        contract.append(
            "HTML pages: port the legacy Razor views (.cshtml: the view, _ViewStart, the "
            "layout and its partials; read them with the tools) to Jinja2 templates under "
            "app/templates/ (.html files; Jinja2 3.1 is installed; keep autoescape on) and "
            "reuse templates that are already there. A recorded page is compared by "
            "structure: every element, attribute and text, in order. Attribute order, "
            "whitespace between tags and HTML comments do not count; class names are a "
            "set. Values and validation messages (data-val-* attributes too) must match. "
            f"A form that had @Html.AntiForgeryToken() must carry a hidden input named "
            f"{antiforgery.FIELD} whose value is app.antiforgery.issue(request, response); "
            "the value itself is not compared. Where a recorded page carries its own full "
            "address (http://127.0.0.1:<port>/...), build it from the request "
            "(str(request.base_url)), never a fixed host or port. Environment.MachineName "
            "is os.environ['MACHINE_NAME'] (set to the legacy machine's name). A date-time "
            "printed from the clock (DateTime.Now, a session start) is compared as present, "
            "not by value: print it in the same .NET format (M/d/yyyy h:mm:ss AM/PM for the "
            "default en-US ToString())."
        )
    if spec.language != "php":  # the session wording above is PHP's; .NET has none yet
        contract = [c for c in contract if not c.startswith("Session:")]
    if contract:
        d["contract"] = contract
    return d


def guards(
    spec: EndpointSpec,
    recording: dict[str, Any],
    code: str,
    replay: dict[str, Any],
    legacy: str = "",
) -> list[str]:
    """Hard-coded recorded responses (a fixed text whose every word and number is in the
    legacy source, such as a static error message or page, is not one), tables never
    touched, overfitting, TLS checks switched off."""
    fired = []
    words = set(_WORD.findall(legacy))
    for r in recording["results"]:
        body = r["body"].strip()
        fixed = bool(legacy) and set(_WORD.findall(body)) <= words  # every word is in the source
        if len(body) >= 12 and body in code and not fixed:
            fired.append(f"recorded response for case {r['id']} is hard-coded in the code")
            break
    low = code.lower()
    for t in spec.writes:
        if t.lower() not in low:
            fired.append(f"the legacy endpoint writes table {t}; the new code never mentions it")
    if any(st.get("scheme") == "https" and st.get("legacy_verifies_tls", True)
           for st in spec.stubs) and _NO_TLS_CHECK.search(code):  # fmt: skip
        fired.append("the port switches TLS certificate checks off; the legacy code keeps them on")
    if replay.get("hidden_failed") and not replay.get("visible_failed"):
        fired.append(
            f"passes the visible cases but fails hidden ones {replay['hidden_failed']}: overfit"
        )
    return fired


def perf(replay: dict[str, Any], tolerance: float) -> tuple[bool, str]:
    old = [c["ms_legacy"] for c in replay.get("cases", []) if c.get("ms_legacy") is not None]
    new = [c["ms_new"] for c in replay.get("cases", []) if c.get("ms_new") is not None]
    if not old or not new:
        return False, "no timings"
    a, b = statistics.median(old), statistics.median(new)
    ok = b <= a * tolerance + 20
    return ok, (
        f"median {b:.1f} ms vs legacy {a:.1f} ms over {len(new)} requests "
        f"(sandbox, synthetic data; not a production benchmark)"
    )


async def migrate_endpoint(
    spec: EndpointSpec,
    *,
    harness: Harness,
    recording: dict[str, Any],
    legacy_root: Path,
    out: Path,
    worker: FixWorker | None,
    cfg: ModeBConfig,
    spent: list[float],
    evidence_dir: Path,
    log: Log,
    legacy_files: dict[str, str] | None = None,
    changed: list[str] | None = None,
    reviewer: Reviewer | None = None,
    source: SourceAdapter | None = None,
) -> EndpointOutcome:
    src = source or PhpSource()
    vis = visible_spec(spec, recording)
    tools = ModeBTools(
        legacy=legacy_root,
        out=out,
        spec=vis,
        check=lambda: check_python(out),
        replay=lambda: harness.replay(spec, out, recording, hidden=False),
        on_call=lambda c: log("tool", {"unit": spec.name, **c}),
    )

    def full_check() -> tuple[dict[str, Any], dict[str, Any]]:
        chk = check_python(out)
        rep = (
            harness.replay(spec, out, recording, hidden=True)
            if chk["ok"]
            else {"error": "does not compile"}
        )
        return chk, rep

    def score(chk: dict[str, Any], rep: dict[str, Any]) -> int:
        if not chk["ok"]:
            return 10_000
        if rep.get("error"):
            return 5_000
        return int(rep["total"] - rep["passed"])

    chk, rep = full_check()
    attempts: list[dict[str, Any]] = []
    stop, cost, n = "", 0.0, 0
    prev: FixResult | None = None
    while score(chk, rep) > 0:
        if worker is None:
            stop = "no worker configured"
            break
        if n >= cfg.max_attempts:
            stop = f"attempt cap reached ({cfg.max_attempts})"
            break
        budget = min(cfg.unit_budget_usd - cost, cfg.run_budget_usd - spent[0])
        if budget <= 0.05:
            stop = f"budget exhausted (endpoint ${cost:.2f}, run ${spent[0]:.2f})"
            break
        n += 1
        before = score(chk, rep)
        ctx: dict[str, Any] = {
            "visible": len(vis["cases"]),
            "hidden": sum(c.hidden for c in spec.cases),
        }
        if changed:
            ctx["notes"] = [
                "catch-up: the legacy code changed since this endpoint was last ported "
                f"({', '.join(changed)}); the recordings are new. Read the legacy files "
                "again and port just the behaviour change."
            ]
        if n > 1:
            vis_fail = [c for c in rep.get("cases", []) if not c["hidden"] and not c["ok"]]
            ctx["failures"] = vis_fail[:10] or rep.get("error") or chk.get("log")
            if rep.get("hidden_failed"):
                ctx.setdefault("notes", []).append(
                    f"{len(rep['hidden_failed'])} hidden case(s) failed: make the code "
                    "general (PHP semantics), not tuned to the visible cases"
                )
        if prev is not None:
            ctx["previous"] = prev.error or prev.summary
        task = FixTask(
            project=spec.project,
            unit_name=spec.name,
            unit_path=spec.script,
            kind=spec.repo,
            goal="replay",
            attempt=n,
            context=ctx,
            max_turns=cfg.max_turns,
            budget_usd=round(budget, 2),
        )
        log("attempt_start", {"unit": spec.name, "n": n, "score": before})
        prev = await worker.fix(task, tools)
        cost += prev.cost_usd
        spent[0] += prev.cost_usd
        _commit(out, f"agent: {spec.name} (attempt {n})\n\n{prev.summary[:2000]}")
        chk, rep = full_check()
        attempts.append(
            {
                "n": n,
                "errors_before": before,
                "errors_after": score(chk, rep),
                "turns": prev.turns,
                "tool_calls": prev.tool_calls,
                "cost_usd": prev.cost_usd,
                "seconds": prev.seconds,
                "model": prev.model,
                "error": prev.error,
                "skills": prev.skills,
                "summary": prev.summary,
            }
        )
        log(
            "attempt_end",
            {"unit": spec.name, "n": n, "score": score(chk, rep), "cost_usd": prev.cost_usd},
        )
        if score(chk, rep) > 0 and score(chk, rep) >= before and n > 1:
            stop = f"no progress in attempt {n}"
            break

    code = "\n".join(p.read_text(errors="replace") for p in sorted((out / "app").rglob("*.py")))
    ladder = Ladder.new()
    ladder.record(1, chk["ok"], "compiles and imports" if chk["ok"] else chk["log"][-300:])
    ladder.skip(2, src.tests_note)
    if chk["ok"] and not rep.get("error"):
        n_hidden = sum(c["hidden"] for c in rep["cases"])
        ladder.record(
            3,
            rep["responses_ok"],
            f"{sum(c['response_ok'] for c in rep['cases'])}/"
            f"{rep['total']} responses identical (incl. {n_hidden} hidden)"
            + (f"; {len(rep['error_pages'])} answered by the legacy runtime's own error page: "
               "status and content type compared, not the page text"
               if rep.get("error_pages") else "")
            + (f"; {len(rep['unstable'])} case(s) not compared, the legacy app answered them "
               f"differently in two recordings: {', '.join(rep['unstable'])} (for a person)"
               if rep.get("unstable") else ""),
        )  # fmt: skip
        ladder.record(
            4,
            rep["db_ok"],
            f"{sum(c['db_ok'] for c in rep['cases'])}/{rep['total']} "
            f"database change sets identical (timestamps normalised); data: {harness.seed_source}",
        )
        if harness.sql is not None:
            # the legacy app sits beside its database on the VM; the migrated app reaches
            # the same database through an SSH tunnel: the two timings do not compare
            ladder.skip(7, "not comparable: the migrated app reaches the legacy database "
                        "through an SSH tunnel, the legacy app runs beside it")  # fmt: skip
        else:
            ok, detail = perf(rep, cfg.perf_tolerance)
            ladder.record(7, ok, detail)
    else:
        why = rep.get("error") or "does not compile"
        ladder.skip(3, f"not replayed: {why}")
        ladder.skip(4, f"not replayed: {why}")
    ladder.skip(
        6, "UI parity: response bodies are compared in rung 3; no browser run for this path"
    )
    legacy_text = "\n".join(
        (legacy_root / f).read_text(errors="replace")
        for f in spec.files
        if (legacy_root / f).is_file()
    )
    fired = (
        guards(spec, recording, code, rep, legacy_text)
        if chk["ok"] and not rep.get("error")
        else []
    )
    if chk["ok"]:
        helpers = set(SKELETON) | set(src.skeleton)  # ours, not the agent's: not guarded
        ported = "\n".join(
            p.read_text(errors="replace")
            for p in sorted((out / "app").rglob("*.py"))
            if p.relative_to(out).as_posix() not in helpers
        )
        fired += src.guards(spec, ported)
    if ladder.rung(7).ran and not ladder.rung(7).passed:
        fired.append("slower than the legacy endpoint in the sandbox (rung 7)")
    untrusted = scan_files(legacy_root, spec.files)
    if untrusted:
        fired.append(untrusted_guard(untrusted))
    if reviewer is None or not reviewer.available:
        review = ReviewOutcome(False, reason=reviewer.reason if reviewer else DEFAULT_NOT_RUN[5])
    elif status_for(ladder, fired, REQUIRED) == "failed":
        review = ReviewOutcome(False, reason="not reviewed: the endpoint failed its checks")
    else:
        old = {f: (legacy_root / f).read_text(errors="replace") for f in spec.files}
        new = {
            str(p.relative_to(out)): p.read_text(errors="replace")
            for p in sorted((out / "app").rglob("*.py"))
        }
        facts = {
            "spec": {"route": spec.route, "inputs": spec.inputs, "reads": spec.reads,
                     "writes": spec.writes, "response": spec.response},
            "ladder": [{"check": r.what, "passed": r.passed, "detail": r.detail}
                       for r in ladder.rungs if r.ran],
            "guards_fired": fired,
        }  # fmt: skip
        review = await reviewer.review(spec.name, src.path_label, old, new, facts)
        if review.cost_usd:
            cost += review.cost_usd
            spent[0] += review.cost_usd
    apply_review(ladder, fired, review)
    status = status_for(ladder, fired, REQUIRED)
    commit = git(["rev-parse", "HEAD"], out).strip()
    ev = {
        "kind": "unit-evidence",
        "project": spec.project,
        "path": f"{src.path_label} (Mode B)",
        "unit": {"name": spec.name, "repo": spec.repo, "path": spec.script, "kind": "endpoint"},
        "cutoff": "",
        "branch": "main (output repo)",
        "commit": commit,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": status,
        "prompt_version": src.prompt_version,
        "ladder": ladder.as_list(),
        "guards": {"fired": fired, "methods_legacy": 0, "methods_migrated": 0},
        "review": review.as_dict(),
        "untrusted_text": untrusted,
        "deterministic": {
            "changes": [],
            "notes": [
                f"spec: inputs {spec.inputs}, reads {spec.reads}, "
                f"writes {spec.writes}, response {spec.response}",
                *src.notes(spec),
            ],
            "missing": [],
        },
        "attempts": attempts,
        "stop_reason": stop,
        "legacy_files": legacy_files or {},
        "catchup_changed": changed,
        "build": {"ok": chk["ok"], "errors": [], "warnings": []},
        "tests": None,
        "changed_files": git(["ls-files", "app"], out).split(),
        "replay": rep,
        "recording": {
            "image": recording["image"],
            "cases": len(recording["results"]),
            "php_errors": recording.get("php_errors", "")[-1000:],
            "compare": "strict (numbers as written, near-now timestamps)"
            if src.strict
            else "default",
        },
    }
    jpath, _ = write_evidence(evidence_dir, spec.slug, ev)
    detail = (
        stop
        if status == "failed"
        else "; ".join(fired)
        or ", ".join(
            f"rung {r.n} {'passed' if r.passed else 'FAILED'}" for r in ladder.rungs if r.ran
        )
    )
    log(
        "unit_end",
        {"unit": spec.name, "status": status, "attempts": n, "cost_usd": round(cost, 4)},
    )
    return EndpointOutcome(spec.name, status, detail, str(jpath), n, round(cost, 4), rep)


async def run_modeb(
    m: Manifest,
    repo: str,
    *,
    worker: FixWorker | None,
    cfg: ModeBConfig,
    log: Log,
) -> dict[str, Any]:
    spec_r = next((r for r in m.repos if r.name == repo), None)
    if spec_r is None:
        raise ValueError(f"no repo {repo!r} in the manifest")
    root = m.repo_root(spec_r)
    src = source_for(spec_r.language)
    g, _ = build_project(m)
    prep = src.prepare(m, spec_r, root, g, cfg, log)
    specs = prep.specs
    out = output_repo(m, repo, src.skeleton)
    base = (m.workspace_root / m.project / "modeb").resolve()
    evidence_dir = base / "evidence"
    t0 = datetime.now(UTC)
    outcomes: list[EndpointOutcome] = []
    stack = Stack()
    stack.run_id = cfg.run_tag + stack.run_id
    harness = Harness(m, base / f"run-{stack.run_id}", stack, strict=src.strict)
    runtime_calls: list[dict[str, Any]] = []
    if cfg.trace:  # opt-in: Xdebug traces of the legacy run (PHP only)
        from lma.graph.runtime import GraphView
        from lma.modeb.harness import PhpRuntime
        from lma.modeb.trace import analyse, traced_runtime

        if not isinstance(prep.runtime, PhpRuntime):
            raise ValueError("--trace needs a PHP legacy runtime")
        prep.runtime = traced_runtime(prep.runtime)
        view = GraphView.from_ir(repo, g, m.project)
    spent = [0.0]
    reviewer = Reviewer.for_manifest(m, getattr(worker, "model", None))
    try:
        runnable = [s for s in specs if not s.unsupported]
        for s in specs:
            if s.unsupported:
                outcomes.append(EndpointOutcome(s.name, "gated", "; ".join(s.unsupported)))
                log("unit_gated", {"unit": s.name, "reasons": s.unsupported})
        todo: list[tuple[EndpointSpec, dict[str, str], list[str] | None]] = []
        for s in runnable:
            hashes = legacy_hashes(root, s)
            prev = previous_evidence(evidence_dir, s.slug)
            s_changed = changed_since(prev, hashes)
            if cfg.changed_only and prev and prev.get("status") == "verified" and not s_changed:
                outcomes.append(
                    EndpointOutcome(
                        s.name,
                        "unchanged",
                        f"verified at {prev.get('generated_at')}; legacy files unchanged, "
                        "not re-run",
                        str(evidence_dir / f"{s.slug}.json"),
                    )
                )
                log("unit_unchanged", {"unit": s.name})
                continue
            todo.append((s, hashes, s_changed))
        harness.recordings = base / "recordings"
        if todo:
            sandbox = getattr(prep.runtime, "sandbox_db", None)
            if callable(sandbox):  # the legacy app's own SQL Server database (B2, Windows host)
                harness.sql = sandbox()
            harness.start(todo[0][0].database)
        for s, hashes, s_changed in todo:
            if prep.runtime is None:  # adapters gate every spec when nothing can record
                raise ValueError(f"{repo}: no legacy runtime to record {s.name}")
            gone = getattr(prep.runtime, "gone", None)
            if callable(gone) and gone():
                outcomes.append(EndpointOutcome(s.name, "gated", gone()))
                log("unit_gated", {"unit": s.name, "reasons": [gone()]})
                continue
            log("unit_start", {"unit": s.name, "cases": len(s.cases)})
            try:
                rec = harness.record_runtime(s, prep.runtime)
            except StackError as e:  # one endpoint's recording failed: the run goes on
                why = f"the legacy recording failed: {str(e)[-300:]}"
                outcomes.append(EndpointOutcome(s.name, "gated", why))
                log("unit_gated", {"unit": s.name, "reasons": [why]})
                continue
            (base / "recordings").mkdir(parents=True, exist_ok=True)
            rec_file = base / "recordings" / f"{s.slug}.json"
            try:
                earlier = json.loads(rec_file.read_text()) if rec_file.exists() else None
            except json.JSONDecodeError:
                earlier = None
            flips = mark_unstable(rec["results"], rec["cases"], earlier, harness.strict)
            if flips:
                log("unstable_on_legacy", {"unit": s.name, "cases": flips})
            rec_file.write_text(json.dumps(rec, indent=1))
            if cfg.trace:
                runtime_calls.append(analyse(view, s, rec, stack.run_id))
            log(
                "recorded",
                {
                    "unit": s.name,
                    "cases": len(rec["results"]),
                    "statuses": sorted({r["status"] for r in rec["results"]}),
                },
            )
            if rec.get("problems"):  # the recording is not the endpoint's behaviour
                outcomes.append(EndpointOutcome(s.name, "gated", "; ".join(rec["problems"])))
                log("unit_gated", {"unit": s.name, "reasons": rec["problems"]})
                continue
            outcomes.append(
                await migrate_endpoint(
                    s,
                    harness=harness,
                    recording=rec,
                    legacy_root=root,
                    out=out,
                    worker=worker,
                    cfg=cfg,
                    spent=spent,
                    evidence_dir=evidence_dir,
                    log=log,
                    legacy_files=hashes,
                    changed=s_changed,
                    reviewer=reviewer,
                    source=src,
                )
            )
    finally:
        stack.close()
        close = getattr(prep.runtime, "close", None)
        if callable(close):  # e.g. the Windows host VM behind a .NET Framework recording
            close()
    counts: dict[str, int] = {}
    for o in outcomes:
        counts[o.status] = counts.get(o.status, 0) + 1
    return {
        "kind": "modeb-run",
        "project": m.project,
        "repo": repo,
        "path": src.path_label,
        "runtime": prep.runtime_info,
        **prep.report,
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
        "endpoints": [
            o.__dict__ | {"replay": {k: v for k, v in o.replay.items() if k != "logs"}}
            for o in outcomes
        ],
        **({"runtime_calls": runtime_calls, "run_id": stack.run_id} if cfg.trace else {}),
    }


def render_modeb(r: dict[str, Any]) -> str:
    out = [
        f"# Mode B run: {r['project']} / {r['repo']}",
        "",
        f"{r['path']}. Legacy runtime {r['runtime']['image']} ({r['runtime']['label']}). "
        "Output repo "
        f"`{r['output_repo']}` at `{r['output_head'][:12]}`. Worker {r['worker']['backend']} "
        f"({r['worker']['model']}), agent cost ${r['cost_usd']:.2f}.",
        "",
        "Verified = compiles, every recorded case (incl. hidden ones) gives the identical response "
        "and the identical database changes, guards clean.",
        "",
        "| Endpoint | Status | Attempts | Cost | Cases passed | Detail |",
        "|---|---|---:|---:|---:|---|",
    ]
    for e in r["endpoints"]:
        rp = e.get("replay") or {}
        cases = f"{rp.get('passed', '-')}/{rp.get('total', '-')}" if rp else "-"
        out.append(
            f"| {e['route']} | **{e['status']}** | {e['attempts']} | ${e['cost_usd']:.2f} | "
            f"{cases} | "
            f"{re.sub(r'[|]', '/', str(e['detail']))[:180]} |"
        )
    st = r.get("phpstan") or {}
    if st.get("ran"):
        counts = ", ".join(f"{k} {v}" for k, v in st.get("counts", {}).items()) or "none"
        out += ["", f"PHPStan (level {st.get('level')}, strict rules, {st.get('seconds')} s): "
                f"{counts}." + (f" Unparsable, excluded: {', '.join(st['excluded'])}."
                                if st.get("excluded") else "")]  # fmt: skip
    elif st:
        out += ["", f"PHPStan did not run: {st.get('error', '')}"]
    rc = r.get("rector") or {}
    if rc.get("ran"):
        counts = ", ".join(f"{k} {v}" for k, v in rc.get("counts", {}).items()) or "none"
        out += ["", f"Rector dry run (level sets up to PHP {rc.get('to')}, {rc.get('seconds')} s): "
                f"{counts}." + (f" Unparsable, excluded: {', '.join(rc['excluded'])}."
                                if rc.get("excluded") else "")]  # fmt: skip
    elif rc:
        out += ["", f"Rector did not run: {rc.get('error', '')}"]
    for t in r.get("runtime_calls") or []:
        out += [
            "",
            f"Runtime calls ({t['endpoint']}, {t['cases']} traced cases): static edges "
            f"confirmed {t['confirmed']}/{t['static_edges']}, dynamic sites settled "
            f"{len(t['settled'])}/{t['dynamic_sites']}, missing edges {len(t['missing'])}.",
        ]
    lb = r.get("legacy_build")
    if lb and lb.get("on"):  # .NET Framework: built on the Windows host during the run
        db = f" Database: {r['database_on_host']} on the host." if r.get("database_on_host") else ""
        out += ["", f"Legacy build: {lb.get('project')} ({lb.get('solution')}) with MSBuild on "
                f"{lb['on']}.{db} Rule pack {r.get('rule_pack')}."]  # fmt: skip
    elif lb:
        how = "cached" if lb.get("cached") else f"{lb.get('seconds')} s"
        keys = ", ".join(lb.get("scrubbed_keys") or []) or "none"
        out += ["", f"Legacy build: {lb.get('project')} ({lb.get('tfm')}) with {lb.get('sdk')}: "
                f"{'ok' if lb.get('ok') else 'FAILED'} ({how}); config values replaced by a "
                f"stand-in: {keys}. Rule pack {r.get('rule_pack')}."]  # fmt: skip
    if (r.get("runtime") or {}).get("gate"):
        out += ["", f"Not recorded: {r['runtime']['gate']}"]
    return "\n".join(out) + "\n"
