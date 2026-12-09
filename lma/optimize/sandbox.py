"""Benchmark sandbox: MariaDB in Docker (offline), the legacy schema and SQL objects,
deterministic synthetic data at scale, NOW() frozen per session. Timings are taken inside
the container (Python driver on the database socket), not around `docker exec`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.ingest.manifest import Manifest
from lma.modeb.harness import Harness
from lma.modeb.stack import LIMITS, PY_IMAGE, SOCKET_DIR, Stack, docker

FROZEN_NOW = "2026-11-30 12:00:00"
FROZEN_EPOCH = 1796040000  # 2026-11-30 12:00:00 UTC


@dataclass
class Probe:
    id: str
    sql: str
    ordered: bool  # compare row order too (the legacy SQL sorts)


@dataclass
class Scale:
    users: int = 500
    orders: int = 20_000
    months: int = 30
    invoice_share: int = 80  # % of orders with an invoice
    extra: dict[str, Any] = field(default_factory=dict)


def synthetic_data(cols: dict[str, list[tuple[str, str]]], scale: Scale) -> str:
    """INSERT ... SELECT over MariaDB's sequence engine: deterministic, never client data.
    Generic per column type, with an edge layer so parity is tested where rewrites break:
    NULLs in every non-key column (~1%, uncorrelated), many-to-one keys (~10% of `*_id`
    values collide) and orphans (~1% point at no row), zero and negative amounts, an extra
    status value, and timestamps exactly on month starts and on NOW() - k months (+/- 1 s)."""
    sizes = {t: scale.orders for t in cols}
    if "users" in sizes:
        sizes["users"] = scale.users
    if "invoices" in sizes:
        sizes["invoices"] = scale.orders * scale.invoice_share // 100
    minutes = scale.months * 30 * 24 * 60
    now = f"TIMESTAMP('{FROZEN_NOW}')"
    k_months = f"((seq DIV 50) % {scale.months})"
    stmts = []
    for t, cs in cols.items():
        n = sizes[t]
        vals = []
        for k, (name, typ) in enumerate(cs):
            ty, low = typ.upper(), name.lower()
            if low == "id":
                vals.append("seq")
                continue
            if low.endswith("_id"):
                ref = sizes.get(low[:-3] + "s", scale.orders)
                expr = (
                    f"CASE WHEN seq % 101 = 0 THEN {ref} + seq "  # orphan
                    f"WHEN seq % 10 = 0 THEN 1 + (seq * 13) % {max(ref // 4, 1)} "  # collisions
                    f"ELSE 1 + (seq * 7) % {ref} END"
                )
            elif ty.startswith(("INT", "BIGINT", "SMALLINT", "TINYINT")):
                expr = "(seq * 13) % 100"
            elif ty.startswith(("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE")):
                expr = (
                    "CASE WHEN seq % 89 = 0 THEN 0 WHEN seq % 83 = 0 THEN -(5 + seq % 50) "
                    "ELSE ROUND(5 + (seq * 37) % 500 + (seq % 100) / 100, 2) END"
                )
            elif ty.startswith(("DATETIME", "TIMESTAMP", "DATE")):
                expr = (
                    f"CASE WHEN seq % 50 = 0 THEN "
                    f"CAST(DATE_FORMAT({now} - INTERVAL {k_months} MONTH, '%Y-%m-01') AS DATETIME) "
                    f"WHEN seq % 50 = 25 THEN {now} - INTERVAL {k_months} MONTH "
                    f"WHEN seq % 50 = 26 THEN {now} - INTERVAL {k_months} MONTH "
                    "- INTERVAL 1 SECOND "
                    f"ELSE {now} - INTERVAL ((seq * 7919) % {minutes}) MINUTE END"
                )
            elif "status" in low:
                expr = "ELT(1 + seq % 4, 'open', 'paid', 'pending', 'void')"
            elif "email" in low:
                expr = "CONCAT('user', seq, '@example.test')"
            else:
                expr = f"CONCAT('{low}-', seq)"
            vals.append(f"IF((seq + {31 * (k + 1)}) % 97 = 0, NULL, {expr})")
        names = ", ".join(f"`{c}`" for c, _ in cs)
        stmts.append(
            f"INSERT INTO `{t}` ({names}) SELECT {', '.join(vals)} FROM seq_1_to_{n};"  # noqa: S608
        )
    return "\n".join(stmts) + "\n"


BENCH_PY = r'''
"""lma benchmark driver: frozen NOW(), warm-up, N timed runs per probe, table checksums."""
import json, sys, time, decimal, datetime
import pymysql

p = json.load(open(sys.argv[1]))
db = pymysql.connect(unix_socket="/run/mysqld/mysqld.sock", user="root", database=p["database"],
                     autocommit=True, charset="utf8mb4")

def norm(v):
    if isinstance(v, decimal.Decimal): return str(v)  # exact: 0 and 0.00 print differently
    if isinstance(v, datetime.datetime): return v.isoformat(sep=" ")
    if isinstance(v, datetime.date): return v.isoformat()
    if isinstance(v, bytes): return v.decode("utf-8", "replace")
    return v

def run(sql):
    with db.cursor() as c:
        c.execute(f"SET timestamp = {p['epoch']}")
        c.execute(sql)
        out = None
        while True:
            if c.description:
                cols = [d[0] for d in c.description]
                rows = [[norm(x) for x in r] for r in c.fetchall()]
                out = {"columns": cols, "rows": rows}
            if not c.nextset():
                break
        return out

res = {"probes": {}}
for pr in p["probes"]:
    try:
        first = run(pr["sql"])
        times, same = [], True
        for _ in range(p["runs"]):
            t0 = time.perf_counter()
            r = run(pr["sql"])
            times.append(round((time.perf_counter() - t0) * 1000, 2))
            same = same and r == first
        res["probes"][pr["id"]] = {"result": first, "ms": times, "stable": same}
    except Exception as e:
        res["probes"][pr["id"]] = {"error": f"{type(e).__name__}: {e}"[:500]}
with db.cursor() as c:
    sums = {}
    for t in p["tables"]:
        c.execute(f"CHECKSUM TABLE `{t}`")
        sums[t] = str(c.fetchone()[1])
res["checksums"] = sums
print(json.dumps(res))
'''


WRITES_PY = r'''
"""lma write driver: run each statement once in order, frozen NOW(), timed."""
import json, sys, time
import pymysql

p = json.load(open(sys.argv[1]))
db = pymysql.connect(unix_socket="/run/mysqld/mysqld.sock", user="root", database=p["database"],
                     autocommit=True, charset="utf8mb4")
out = []
with db.cursor() as c:
    c.execute(f"SET timestamp = {p['epoch']}")
    for w in p["writes"]:
        t0 = time.perf_counter()
        try:
            n = c.execute(w["sql"])
            ms = round((time.perf_counter() - t0) * 1000, 2)
            out.append({"id": w["id"], "rows": n, "ms": ms})
        except Exception as e:
            out.append({"id": w["id"], "error": f"{type(e).__name__}: {e}"[:300]})
print(json.dumps({"writes": out}))
'''


class OptSandbox:
    def __init__(self, m: Manifest, database: str, work: Path, scale: Scale) -> None:
        self.stack = Stack()
        self.h = Harness(m, work / f"opt-{self.stack.run_id}", self.stack)
        self.database = database
        self.scale = scale

    def __enter__(self) -> OptSandbox:
        self.h.start(self.database)
        self.exec_sql(synthetic_data(self.h.cols or {}, self.scale))
        return self

    def __exit__(self, *_: object) -> None:
        self.stack.close()

    @property
    def db(self) -> str:
        return self.stack._name("db")

    def exec_sql(self, script: str) -> str | None:
        """Run a script with the mariadb client (DELIMITER works). Returns the error, if any."""
        from lma.modeb.stack import StackError

        try:
            docker(["exec", "-i", self.db, "mariadb", "-uroot", self.database], stdin=script)
            return None
        except StackError as e:
            return str(e)[-600:]

    def bench(self, probes: list[Probe], runs: int = 5) -> dict[str, Any]:
        work = self.h.work
        (work / "bench.py").write_text(BENCH_PY)
        (work / "bench.json").write_text(
            json.dumps(
                {
                    "database": self.database,
                    "epoch": FROZEN_EPOCH,
                    "runs": runs,
                    "tables": self.h.tables,
                    "probes": [pr.__dict__ for pr in probes],
                }
            )
        )
        out = docker(
            [
                "run",
                "--rm",
                "--network",
                "none",
                *LIMITS,
                "-v",
                f"{work.resolve()}:/lma",
                "-v",
                f"{self.stack.sock_volume}:{SOCKET_DIR}",
                PY_IMAGE,
                "python",
                "/lma/bench.py",
                "/lma/bench.json",
            ],
            timeout=1800,
        )
        data: dict[str, Any] = json.loads(out.strip().splitlines()[-1])
        return data

    def run_writes(self, writes: list[dict[str, Any]], tag: str = "w") -> list[dict[str, Any]]:
        """Run DML statements once each, in order (NOW() frozen), timed in the container."""
        work = self.h.work
        (work / "writes.py").write_text(WRITES_PY)
        (work / f"{tag}.json").write_text(
            json.dumps({"database": self.database, "epoch": FROZEN_EPOCH, "writes": writes})
        )
        out = docker(
            ["run", "--rm", "--network", "none", *LIMITS, "-v", f"{work.resolve()}:/lma",
             "-v", f"{self.stack.sock_volume}:{SOCKET_DIR}", PY_IMAGE,
             "python", "/lma/writes.py", f"/lma/{tag}.json"],
            timeout=600,
        )  # fmt: skip
        res: list[dict[str, Any]] = json.loads(out.strip().splitlines()[-1])["writes"]
        return res
