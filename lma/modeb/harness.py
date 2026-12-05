"""Record the legacy endpoint, replay the migrated one: same database seed, same cases."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lma.ingest.manifest import Manifest
from lma.modeb.compare import compare_all
from lma.modeb.spec import SEED_N, EndpointSpec, seed_rows, table_columns
from lma.modeb.stack import PY_IMAGE, SOCKET_DIR, Stack, StackError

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


@dataclass
class Harness:
    manifest: Manifest
    work: Path  # scratch folder for this run (mounted into the containers)
    stack: Stack
    database: str = "app"
    tables: list[str] | None = None
    cols: dict[str, list[tuple[str, str]]] | None = None
    sql_sources: list[str] | None = None

    def start(self, database: str) -> None:
        self.work.mkdir(parents=True, exist_ok=True)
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

    def seed_for(self, spec: EndpointSpec) -> list[str]:
        return seed_rows(self.cols or {}, SEED_N, boundaries=spec.boundaries)

    def _payload(
        self, spec: EndpointSpec, port: int, hidden: bool, seed: list[str]
    ) -> dict[str, Any]:
        cases = [c.__dict__ for c in spec.cases if hidden or not c.hidden]
        return {
            "database": self.database,
            "tables": self.tables,
            "seed": seed,
            "base_url": f"http://127.0.0.1:{port}",
            "cases": cases,
        }

    def record(
        self, spec: EndpointSpec, image: str, src: Path, env: dict[str, str]
    ) -> dict[str, Any]:
        work = self.work / f"legacy-{spec.slug}"
        app = self.stack.start_php(image, src, {spec.pattern: spec.script}, env, work)
        try:
            seed = self.seed_for(spec)
            out = self.stack.drive(app, work, self._payload(spec, 8000, True, seed))
        finally:
            errors = (
                (work / "php-errors.log").read_text(errors="replace")
                if (work / "php-errors.log").exists()
                else ""
            )
            self.stack.stop_app(app)
        hidden = {c.id for c in spec.cases if c.hidden}
        for r in out["results"]:
            r["hidden"] = r["id"] in hidden
        return {
            "endpoint": spec.route,
            "image": image,
            "results": out["results"],
            "php_errors": errors[-4000:],
            "seed": seed,
            "cases": [c.__dict__ for c in spec.cases],
            "tables": self.tables,
            "sql_sources": self.sql_sources,
        }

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
        app = self.stack.start_python(app_dir, env)
        try:
            out = self.stack.drive(
                app, work, self._payload(spec, 8001, hidden, recording["seed"]), timeout=300
            )
        except StackError as e:
            logs = self.stack.logs(app)
            self.stack.stop_app(app)
            return {"error": f"the app did not serve: {str(e)[-300:]}", "logs": logs[-2500:]}
        logs = self.stack.logs(app)
        self.stack.stop_app(app)
        rec = [r for r in recording["results"] if hidden or not r.get("hidden")]
        cmp = compare_all(rec, out["results"])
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
