"""Load a generated YARP config in the real YARP (.NET 10, Docker, no network) and replay
probe requests through it: one per route (a sample URL built from its template), the same
URL in upper case, a wrong-method probe for method-restricted routes, and an unknown path.

A probe's expected cluster is the generated route's, except where routes that go to
different clusters overlap (flagged for a person): those are recorded, not asserted.
Image: infra/yarp-check (`make yarp-check`)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from lma.delivery.yarp import _TOKEN, LEGACY, overlaps, parse_param

IMAGE = "lma-yarp-check:1"
SAMPLE = {
    "int": "7",
    "long": "7",
    "bool": "true",
    "datetime": "2020-01-02",
    "decimal": "1.5",
    "double": "1.5",
    "float": "1.5",
    "alpha": "abc",
    "guid": "6f9619ff-8b86-d011-b42d-00c04fc964ff",
}
ALL_METHODS = ("GET", "POST", "PUT", "DELETE", "PATCH")


class YarpCheckUnavailable(RuntimeError):
    pass


def sample_path(template: str) -> str | None:
    """A request path the template matches; None if a constraint has no safe sample."""
    bad = False

    def val(m: re.Match[str]) -> str:
        nonlocal bad
        p = parse_param(m.group(1))
        if p.catch_all:
            return "x/y"
        for c in p.constraints:
            base = c.split("(", 1)[0].lower()
            if base in SAMPLE:
                return SAMPLE[base]
            if base not in ("minlength", "maxlength", "length", "required"):
                bad = True  # regex / range / min / max: no generic sample
        return "s1"

    out = _TOKEN.sub(val, template)
    return None if bad else out


def make_probes(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    probes: list[dict[str, Any]] = []
    for i, r in enumerate(routes):
        path = sample_path(r["path"])
        if path is None:
            continue
        others = [
            o
            for o in routes
            if o is not r and o["cluster"] != r["cluster"] and overlaps(o["path"], r["path"])
        ]
        assert_it = not others
        method = r["methods"][0] if r["methods"] else "GET"
        base = {"route": i, "expect": r["cluster"], "assert": assert_it}
        probes.append({"id": f"r{i}", "method": method, "path": path, **base})
        if path.upper() != path:
            probes.append({"id": f"r{i}-case", "method": method, "path": path.upper(), **base})
        if r["methods"]:
            wrong = next(m for m in ALL_METHODS if m not in r["methods"])
            # another route may take that method on the same path; only assert when none does
            taken = any(
                o is not r
                and overlaps(o["path"], r["path"])
                and (not o["methods"] or wrong in o["methods"])
                for o in routes
            )
            probes.append(
                {
                    "id": f"r{i}-wrong-method",
                    "method": wrong,
                    "path": path,
                    "route": i,
                    "expect": LEGACY,
                    "assert": not taken,
                }
            )
    probes.append(
        {
            "id": "unknown",
            "method": "GET",
            "path": "/lma-no-such-path/x",
            "route": None,
            "expect": LEGACY,
            "assert": True,
        }
    )
    return probes


def run_check(config: str, routes: list[dict[str, Any]], image: str = IMAGE) -> dict[str, Any]:
    probes = make_probes(routes)
    with tempfile.TemporaryDirectory(prefix="lma-yarp-") as tmp:
        d = Path(tmp)
        (d / "config.json").write_text(config)
        (d / "probes.json").write_text(json.dumps(probes))
        name = f"lma-yarp-check-{uuid.uuid4().hex[:12]}"
        argv = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            "none",
            "-v",
            f"{d}:/work",
            image,
            "/work/config.json",
            "/work/probes.json",
            "/work/out.json",
        ]
        try:
            run = subprocess.run(argv, capture_output=True, text=True, timeout=300, check=False)  # noqa: S603
        except (OSError, subprocess.TimeoutExpired) as e:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)  # noqa: S603, S607
            raise YarpCheckUnavailable(f"docker run failed: {e}") from e
        out_file = d / "out.json"
        if not out_file.is_file():
            raise YarpCheckUnavailable(
                f"{image} did not run (build it with `make yarp-check`): "
                f"{(run.stderr or run.stdout).strip()[-400:]}"
            )
        out = json.loads(out_file.read_text())
    by_id = {r["id"]: r for r in out["results"]}
    rows, failed = [], 0
    for p in probes:
        got = by_id.get(p["id"], {})
        ok = got.get("upstream") == p["expect"]
        if p["assert"] and not ok:
            failed += 1
        rows.append(
            {
                **p,
                "upstream": got.get("upstream"),
                "status": got.get("status"),
                "ok": ok,
                "error": got.get("error"),
            }
        )
    asserted = [r for r in rows if r["assert"]]
    return {
        "image": image,
        "yarp_loaded": out["yarp_loaded"],
        "start_error": out["start_error"],
        "routes": out["routes"],
        "probes": len(rows),
        "asserted": len(asserted),
        "passed": sum(r["ok"] for r in asserted),
        "failed": failed,
        "not_asserted": [r for r in rows if not r["assert"]],
        "failures": [r for r in asserted if not r["ok"]],
        "ok": bool(out["yarp_loaded"]) and failed == 0,
    }
