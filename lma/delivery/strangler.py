"""Run the generated strangler config for real: legacy PHP, the migrated FastAPI app and
nginx share one offline network namespace; every recording is replayed THROUGH the proxy.

Passes when (a) every recorded case gives the recorded response and database changes,
(b) each case was served by the upstream the route table says (X-Lma-Upstream), and
(c) endpoints without a recording (gated) still reach legacy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lma.delivery.routes import NEW, Route, render_nginx
from lma.ingest.manifest import Manifest
from lma.modeb.compare import compare_all
from lma.modeb.harness import Harness
from lma.modeb.spec import EndpointSpec
from lma.modeb.stack import SOCKET_DIR, Stack, StackError

PROXY_PORT, LEGACY_PORT, NEW_PORT = 8080, 8000, 8001


def strangler_check(
    m: Manifest,
    *,
    routes: list[Route],
    specs: dict[str, EndpointSpec],
    legacy_root: Path,
    legacy_image: str,
    env: dict[str, str],
    app_dir: Path,
    recordings: Path,
    database: str,
    work: Path,
) -> dict[str, Any]:
    stack = Stack()
    harness = Harness(m, work / f"strangler-{stack.run_id}", stack)
    conf = harness.work / "strangler.conf"
    report: dict[str, Any] = {"endpoints": [], "ok": False}
    try:
        harness.start(database)
        conf.write_text(
            render_nginx(
                routes,
                legacy=f"127.0.0.1:{LEGACY_PORT}",
                migrated=f"127.0.0.1:{NEW_PORT}",
                listen=PROXY_PORT,
            )
        )
        legacy = stack.start_php(
            legacy_image,
            legacy_root,
            {r.pattern: r.script for r in routes},
            env,
            harness.work / "legacy",
            port=LEGACY_PORT,
        )
        ns = f"container:{legacy}"
        stack.start_python(
            app_dir,
            {
                "DATABASE_URL": f"mysql+pymysql://root@localhost/{database}"
                f"?unix_socket={SOCKET_DIR}/mysqld.sock&charset=utf8mb4"
            },
            port=NEW_PORT,
            network=ns,
        )
        stack.start_proxy(conf, ns)
        # Wait for the migrated app itself: the driver's own ping goes through nginx, which
        # answers as soon as legacy is up, so uvicorn could still be starting (502s).
        stack.drive(
            legacy,
            harness.work,
            {"database": database, "tables": [], "seed": [],
             "base_url": f"http://127.0.0.1:{NEW_PORT}", "cases": []},
        )  # fmt: skip
        base = f"http://127.0.0.1:{PROXY_PORT}"
        for r in routes:
            spec = specs.get(r.route)
            rec_path = recordings / f"{spec.slug}.json" if spec else None
            row: dict[str, Any] = {"route": r.route, "expected_upstream": r.upstream}
            if spec is None or rec_path is None or not rec_path.is_file():
                # no recording (gated / never recorded): it must still reach legacy
                out = stack.drive(
                    legacy,
                    harness.work,
                    {
                        "database": database,
                        "tables": harness.tables,
                        "seed": [],
                        "base_url": base,
                        "cases": [{"id": "probe", "method": "GET", "path": r.route}],
                    },
                )
                got = out["results"][0]
                row |= {
                    "recorded": False,
                    "upstreams": [got.get("upstream")],
                    "ok": r.upstream != NEW and got.get("upstream") == "legacy",
                    "detail": f"probe GET {r.route}: HTTP {got['status']} via "
                    f"{got.get('upstream')}",
                }
                report["endpoints"].append(row)
                continue
            rec = json.loads(rec_path.read_text())
            cases = rec.get("cases") or [c.__dict__ for c in spec.cases]
            out = stack.drive(
                legacy,
                harness.work,
                {
                    "database": database,
                    "tables": rec["tables"],
                    "seed": rec["seed"],
                    "base_url": base,
                    "cases": cases,
                },
            )
            cmp = compare_all(rec["results"], out["results"])
            ups = sorted({str(x.get("upstream")) for x in out["results"]})
            row |= {
                "recorded": True,
                "cases": cmp["total"],
                "passed": cmp["passed"],
                "upstreams": ups,
                "ok": cmp["passed"] == cmp["total"] and ups == [r.upstream],
                "detail": f"{cmp['passed']}/{cmp['total']} recorded cases identical through "
                f"the proxy, served by {', '.join(ups)}",
                "problems": [p for c in cmp["cases"] for p in c["problems"]][:5],
            }
            report["endpoints"].append(row)
        report["ok"] = all(e["ok"] for e in report["endpoints"])
        report["proxy"] = "nginx (generated config), offline, shared loopback"
    except StackError as e:
        report["error"] = str(e)[-800:]
    finally:
        stack.close()
    return report
