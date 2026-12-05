"""Data / schema scripts: run on a SANDBOX copy only (CLAUDE.md layer 10).

The sandbox is a throwaway MariaDB in Docker, offline, built from the manifest's schema
files and the synthetic seed (never client data, never a client connection). We record row
counts, CHECKSUM TABLE and the columns of every table before and after the script, and the
script's own errors. Running it on production stays with a person."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lma.ingest.manifest import Manifest
from lma.modeb.harness import Harness
from lma.modeb.spec import seed_rows
from lma.modeb.stack import Stack, StackError, docker

SUPPORTED = {"mysql", "mariadb"}


def _sql(db: str, database: str, query: str) -> list[list[str]]:
    out = docker(["exec", db, "mariadb", "-uroot", "-N", "-B", database, "-e", query])
    return [ln.split("\t") for ln in out.splitlines() if ln.strip()]


def _state(db: str, database: str) -> dict[str, dict[str, Any]]:
    tables = [r[0] for r in _sql(db, database, "SHOW TABLES")]
    out: dict[str, dict[str, Any]] = {}
    for t in tables:
        rows = int(_sql(db, database, f"SELECT COUNT(*) FROM `{t}`")[0][0])  # noqa: S608
        checksum = _sql(db, database, f"CHECKSUM TABLE `{t}`")[0][1]
        cols = [r[0] for r in _sql(db, database, f"SHOW COLUMNS FROM `{t}`")]
        out[t] = {"rows": rows, "checksum": checksum, "columns": cols}
    return out


def dry_run(m: Manifest, script: Path, database: str, work: Path) -> dict[str, Any]:
    dialects = {d.dialect.lower() for d in m.databases}
    if not dialects & SUPPORTED:
        return {
            "ok": False,
            "ran": False,
            "error": f"no sandbox for dialect(s) {sorted(dialects) or ['none declared']}: "
            "a person must run this script on a copy",
        }
    stack = Stack()
    h = Harness(m, work / f"data-{stack.run_id}", stack)
    rep: dict[str, Any] = {"script": str(script), "ran": False, "ok": False}
    try:
        h.start(database)
        db = stack._name("db")
        for stmt in seed_rows(h.cols or {}):
            _sql(db, database, stmt)
        before = _state(db, database)
        try:
            docker(
                ["exec", "-i", db, "mariadb", "-uroot", database],
                stdin=script.read_text(encoding="utf-8"),
            )
            rep["ran"], rep["script_error"] = True, None
        except StackError as e:
            rep["ran"], rep["script_error"] = True, str(e)[-600:]
        after = _state(db, database)
        tables: list[dict[str, Any]] = []
        for t in sorted(set(before) | set(after)):
            b, a = before.get(t), after.get(t)
            tables.append(
                {
                    "table": t,
                    "rows_before": b["rows"] if b else None,
                    "rows_after": a["rows"] if a else None,
                    "checksum_changed": (b or {}).get("checksum") != (a or {}).get("checksum"),
                    "columns_added": sorted(set(a["columns"]) - set(b["columns"]))
                    if a and b
                    else [],
                    "columns_removed": sorted(set(b["columns"]) - set(a["columns"]))
                    if a and b
                    else [],
                    "created": b is None,
                    "dropped": a is None,
                }
            )
        rep["tables"] = tables
        rep["rows_lost"] = [
            t["table"]
            for t in tables
            if t["rows_before"] is not None and (t["rows_after"] or 0) < t["rows_before"]
        ]
        rep["ok"] = rep["script_error"] is None
        rep["sandbox"] = "MariaDB 11.4 in Docker, offline, synthetic seed"
    except StackError as e:
        rep["error"] = str(e)[-800:]
    finally:
        stack.close()
    return rep


def render_dry_run(r: dict[str, Any]) -> str:
    out = [f"# Data script dry run: `{r.get('script', '')}`", ""]
    if not r.get("ran"):
        return "\n".join([*out, f"Not run: {r.get('error')}"]) + "\n"
    out += [
        f"Sandbox: {r.get('sandbox')}. Script "
        + ("ran without errors." if r["ok"] else f"FAILED: {r['script_error']}"),
        "",
        "Production: a person runs it (the agent never touches a client database).",
        "",
        "| table | rows before | rows after | checksum | columns added | columns removed |",
        "|---|---:|---:|---|---|---|",
    ]
    for t in r["tables"]:
        state = (
            "created"
            if t["created"]
            else "dropped"
            if t["dropped"]
            else ("changed" if t["checksum_changed"] else "same")
        )
        out.append(
            f"| {t['table']} | {t['rows_before']} | {t['rows_after']} | {state} | "
            f"{', '.join(t['columns_added'])} | {', '.join(t['columns_removed'])} |"
        )
    if r.get("rows_lost"):
        out += ["", f"**Rows lost in: {', '.join(r['rows_lost'])}** (check before any real run)"]
    return "\n".join(out) + "\n"
