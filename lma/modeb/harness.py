"""Record the legacy endpoint, replay the migrated one: same database seed, same cases."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from lma.ingest.manifest import Manifest
from lma.modeb import antiforgery
from lma.modeb.compare import compare_all, squash_error_pages
from lma.modeb.spec import SEED_N, EndpointSpec, seed_rows, table_columns
from lma.modeb.sqlserver import MAX_BASELINE_ROWS, SKIP_TABLES, SqlSandbox
from lma.modeb.stack import PY_IMAGE, SMTP_PORT, SOCKET_DIR, Stack, StackError
from lma.modeb.tls import make_tls

_SQL_OBJECT = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*\S+\s+)?"
    r"(?:VIEW|PROCEDURE|FUNCTION|TRIGGER)\b",
    re.I,
)


def init_sql(m: Manifest) -> tuple[str, list[str]]:
    """Schema files from the manifest, then SQL objects (views, procedures) found in the repos.
    Returns (sql, sources)."""
    parts, sources = [], []
    for db in m.databases:
        for f in db.schema_files:
            p = m.resolve(f)
            parts.append(p.read_text(encoding="utf-8"))
            sources.append(f)
    for spec in m.repos:
        root = m.repo_root(spec)
        for p in sorted(root.rglob("*.sql")) if root.is_dir() else []:
            text = p.read_text(encoding="utf-8", errors="replace")
            if _SQL_OBJECT.search(text):
                parts.append(text)
                sources.append(f"{spec.name}/{p.relative_to(root).as_posix()}")
    return "\n\n".join(parts) + "\n", sources


def _slug(repo: str, route: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"{repo}-{route}".lower()).strip("-")


def stub_responses(spec: EndpointSpec, recordings: Path | None) -> list[dict[str, Any]]:
    """What each stubbed service answers: for a call the graph links to another repo's
    endpoint (CALLS_HTTP), that endpoint's own recorded 200 response when it has been
    recorded; otherwise the driver's default (200, `{}`), and the evidence says so."""
    out = []
    for st in spec.stubs:
        responses = []
        for c in st["calls"]:
            path = "/" + c["url"].split("://", 1)[-1].partition("/")[2]
            parts = str(c["endpoint"]).split(":", 2)  # Endpoint:<repo>:<METHOD> <route>
            r = None
            if recordings is not None and len(parts) == 3 and " " in parts[2]:
                f = recordings / f"{_slug(parts[1], parts[2].split(' ', 1)[1])}.json"
                if f.is_file():
                    rec = json.loads(f.read_text())
                    r = next((x for x in rec["results"] if x["status"] == 200), None)
            responses.append(
                {"method": "ANY", "path": path.split("?")[0],
                 "status": r["status"] if r else 200,
                 "content_type": (r["content_type"] or "text/html") if r else "application/json",
                 "body": r["body"] if r else "{}",
                 "source": f"recorded response of {c['endpoint']}" if r else "default stub"}
            )  # fmt: skip
        out.append({"host": st["host"], "port": st["port"],
                    "scheme": st.get("scheme", "http"), "responses": responses})  # fmt: skip
    return out


def https_hosts(spec: EndpointSpec) -> list[str]:
    return sorted({st["host"] for st in spec.stubs if st.get("scheme") == "https"})


def prepare_tls(spec: EndpointSpec, work: Path) -> bool:
    """A fresh CA + host certs in `work/tls` when the endpoint calls HTTPS (never reused:
    every recording and every replay makes its own)."""
    hosts = https_hosts(spec)
    if hosts:
        make_tls(work / "tls", hosts)
    return bool(hosts)


# time allowed for one driver run: a base plus a share per case (a case on the Windows host
# resets the database over the tunnel and may fetch a token first: several seconds)
DRIVE_S = 600
CASE_S = 20


class LegacyRuntime(Protocol):
    """How a source adapter runs the legacy app for one recording (PHP, .NET, ...)."""

    image: str
    port: int

    def start(self, stack: Stack, spec: EndpointSpec, work: Path) -> str: ...

    def errors(self, stack: Stack, app: str, work: Path) -> str: ...


@dataclass
class PhpRuntime:
    """PHP's built-in server with the rewrite rules as a router (B3). `php_args` non-empty
    means a traced recording (Xdebug loaded, one trace per case, lma/modeb/trace.py)."""

    image: str
    src: Path
    env: dict[str, str]
    port: int = 8000
    php_args: list[str] = field(default_factory=list)

    @property
    def trace(self) -> bool:
        return bool(self.php_args)

    def start(self, stack: Stack, spec: EndpointSpec, work: Path) -> str:
        hosts = sorted({st["host"] for st in spec.stubs})
        tls = prepare_tls(spec, work)
        if self.trace:
            traces = work / "traces"
            traces.mkdir(parents=True, exist_ok=True)
            for old in traces.glob("*.xt"):
                old.unlink()
        return stack.start_php(
            self.image, self.src, {spec.pattern: spec.script}, self.env, work, self.port, hosts,
            self.php_args, tls=tls,
        )  # fmt: skip

    def errors(self, stack: Stack, app: str, work: Path) -> str:
        log = work / "php-errors.log"
        return log.read_text(errors="replace") if log.exists() else ""


@dataclass
class Harness:
    manifest: Manifest
    work: Path  # scratch folder for this run (mounted into the containers)
    stack: Stack
    database: str = "app"
    tables: list[str] | None = None
    cols: dict[str, list[tuple[str, str]]] | None = None
    sql_sources: list[str] | None = None
    recordings: Path | None = None  # earlier recordings: answers for the HTTP stubs
    strict: bool = False  # compare JSON numbers as written + only near-now timestamps (B2)
    base_rows: list[str] | None = None  # fixed seed for every case (else the synthetic seed)
    # the legacy app's own SQL Server database instead of the MariaDB sandbox (B2 on the
    # Windows host); its baseline (tables, rows, counters) is the seed of every case
    sql: SqlSandbox | None = None
    baseline: dict[str, Any] | None = None

    @property
    def seed_source(self) -> str:
        if self.sql is not None:
            return (f"the legacy app's own database on {self.sql.label}, as the app created "
                    "and seeded it (baseline read before the first case)")  # fmt: skip
        return "synthetic rows generated from the schema"

    def start(self, database: str) -> None:
        self.work.mkdir(parents=True, exist_ok=True)
        if self.sql is not None:
            self._start_sql()
            return
        self.database = database
        sql, self.sql_sources = init_sql(self.manifest)
        (self.work / "init.sql").write_text(sql)
        schema = "\n".join(
            self.manifest.resolve(f).read_text(encoding="utf-8")
            for db in self.manifest.databases
            for f in db.schema_files
        )
        self.cols = table_columns(schema)
        self.tables = list(self.cols)
        self.stack.start_db(database, self.work / "init.sql")

    def _start_sql(self) -> None:
        """No local database: read the baseline of the app's database through the link."""
        if self.sql is None:
            return
        self.database = self.sql.database
        self.sql_sources = [self.seed_source]
        self.stack.start_sql_gateway(self.sql.tunnel_port)
        link = self.stack.start_sql_link()
        work = self.work / "baseline"
        work.mkdir(parents=True, exist_ok=True)
        try:
            out = self.stack.drive(
                link, work,
                {"mode": "baseline", "database": self.database, "db": self.sql.payload(),
                 "skip_tables": list(SKIP_TABLES), "max_rows": MAX_BASELINE_ROWS},
                env=self.sql.env(),
            )  # fmt: skip
        finally:
            self.stack.stop_app(link)
        self.baseline = out["baseline"]
        self.tables = list(out["baseline"]["tables"])
        self.cols = {t: list(zip(m["cols"], m["types"], strict=True))
                     for t, m in out["baseline"]["tables"].items()}  # fmt: skip

    def seed_for(self, spec: EndpointSpec) -> Any:
        if self.baseline is not None:
            return self.baseline
        if self.base_rows is not None:
            return self.base_rows
        cred = spec.credentials or spec.login  # synthetic users for a login flow
        return seed_rows(self.cols or {}, SEED_N, boundaries=spec.boundaries, credentials=cred)

    def _payload(
        self, spec: EndpointSpec, port: int, hidden: bool, seed: Any, trace: bool = False,
        target: bool = False,
    ) -> dict[str, Any]:  # fmt: skip
        cases = [c.__dict__ for c in spec.cases if hidden or not c.hidden]
        return {
            **({"db": self.sql.payload()} if self.sql is not None else {}),
            "database": self.database,
            "tables": self.tables,
            "seed": seed,
            "base_url": f"http://127.0.0.1:{port}",
            "cases": cases,
            "session": spec.session,
            "stubs": stub_responses(spec, self.recordings),
            "mail": spec.mail,
            "smtp_port": SMTP_PORT,
            "trace": trace,
            "antiforgery": antiforgery.payload(spec, target),
        }

    def record(
        self, spec: EndpointSpec, image: str, src: Path, env: dict[str, str]
    ) -> dict[str, Any]:
        """Record a PHP endpoint (B3)."""
        return self.record_runtime(spec, PhpRuntime(image, src, env))

    def record_runtime(self, spec: EndpointSpec, runtime: LegacyRuntime) -> dict[str, Any]:
        """Run the legacy app on `runtime`, send every case (hidden ones too), keep the
        responses, database changes and side effects as the expected behaviour."""
        work = self.work / f"legacy-{spec.slug}"
        work.mkdir(parents=True, exist_ok=True)
        image = runtime.image
        app = runtime.start(self.stack, spec, work)
        try:
            seed = self.seed_for(spec)
            trace = bool(getattr(runtime, "trace", False))
            out = self.stack.drive(
                app, work, self._payload(spec, runtime.port, True, seed, trace),
                timeout=DRIVE_S + CASE_S * len(spec.cases), env=self._env(),
            )  # fmt: skip
        finally:
            errors = runtime.errors(self.stack, app, work)
            self.stack.stop_app(app)
        hidden = {c.id for c in spec.cases if c.hidden}
        also = list(getattr(runtime, "own_addresses", None) or [])
        for r in out["results"]:
            r["hidden"] = r["id"] in hidden
            for x in [r, *(r.get("steps") or [])] if also else []:
                x["base_also"] = also  # other addresses the app knows itself by
        squash_error_pages(out["results"])
        want = {c.id for c in spec.cases if getattr(c, "antiforgery", None) == "valid"}
        no_token = sorted(r["id"] for r in out["results"]
                          if r["id"] in want and r.get("antiforgery") != "issued")  # fmt: skip
        return {
            "endpoint": spec.route,
            "stubs": [
                {
                    "host": st["host"],
                    "port": st["port"],
                    "scheme": st["scheme"],
                    "responses": [
                        {k: r[k] for k in ("method", "path", "status", "source")}
                        for r in st["responses"]
                    ],
                }
                for st in self._payload(spec, 8000, True, [])["stubs"]
            ],
            "image": image,
            # the legacy machine's name (Environment.MachineName on a page): the migrated
            # app gets the same one as MACHINE_NAME
            "machine": str(getattr(runtime, "machine", "") or ""),
            "results": out["results"],
            "php_errors": errors[-4000:],
            "seed": seed,
            "cases": [c.__dict__ for c in spec.cases],
            "tables": self.tables,
            "sql_sources": self.sql_sources,
            "seed_source": self.seed_source,
            "db": "mssql" if self.sql is not None else "mysql",
            "work": str(work),
            "traced": trace,
            # cases that needed an anti-forgery token the legacy page did not issue: the
            # recording does not show the behaviour behind the token check
            "problems": [f"no anti-forgery token issued for case(s) {', '.join(no_token)} "
                         "by the legacy form page"] if no_token else [],
        }  # fmt: skip

    def _env(self) -> dict[str, str] | None:
        return self.sql.env() if self.sql is not None else None

    def _clean(self, text: str) -> str:
        """Logs and errors never carry this run's database password."""
        return text.replace(self.sql.password, "[REDACTED]") if self.sql is not None else text

    def _stop(self, app: str, link: str | None) -> None:
        self.stack.stop_app(app)
        if link:
            self.stack.stop_app(link)

    def replay(
        self, spec: EndpointSpec, app_dir: Path, recording: dict[str, Any], hidden: bool
    ) -> dict[str, Any]:
        """Start the migrated app, replay the cases (hidden ones only if `hidden`), compare."""
        work = self.work / f"target-{spec.slug}"
        work.mkdir(parents=True, exist_ok=True)
        env = {
            "DATABASE_URL": f"mysql+pymysql://root@localhost/{self.database}"
            f"?unix_socket={SOCKET_DIR}/mysqld.sock&charset=utf8mb4"
        }
        tls = prepare_tls(spec, work)
        link, secret = None, None
        if self.sql is not None:  # the app's only way out is the database link
            link = self.stack.start_sql_link()
            env, secret = {}, {"DATABASE_URL": self.sql.url()}
        if recording.get("machine"):
            env = {**env, "MACHINE_NAME": recording["machine"]}
        app = self.stack.start_python(
            app_dir, env, work=work, hosts=sorted({st["host"] for st in spec.stubs}), tls=tls,
            network=f"container:{link}" if link else "none", secret_env=secret,
        )  # fmt: skip
        try:
            out = self.stack.drive(
                link or app, work,
                self._payload(spec, 8001, hidden, recording["seed"], target=True),
                timeout=300 + CASE_S * len(recording["results"]), env=self._env(),
            )  # fmt: skip
        except StackError as e:
            logs = self._clean(self.stack.logs(app))
            self._stop(app, link)
            return {"error": f"the app did not serve: {self._clean(str(e))[-300:]}",
                    "logs": logs[-2500:]}  # fmt: skip
        logs = self._clean(self.stack.logs(app))
        self._stop(app, link)
        rec = [r for r in recording["results"] if hidden or not r.get("hidden")]
        cmp = compare_all(rec, out["results"], strict=self.strict)
        cmp["logs"] = logs[-2500:]
        return cmp


def check_python(app_dir: Path) -> dict[str, Any]:
    """Rung 1 for Python targets: byte-compile and import the app (no network, read-only)."""
    argv = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "-v",
        f"{app_dir.resolve()}:/app:ro",
        "-w",
        "/app",
        "-e",
        "PYTHONPYCACHEPREFIX=/tmp/pyc",
        "-e",
        "DATABASE_URL=sqlite://",
        PY_IMAGE,
        "sh",
        "-c",
        "python -m compileall -q app && python -c 'import app.main'",
    ]
    out = subprocess.run(argv, capture_output=True, text=True, timeout=180, check=False)  # noqa: S603
    return {"ok": out.returncode == 0, "log": (out.stdout + out.stderr)[-3000:]}
