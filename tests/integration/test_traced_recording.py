"""Needs Docker with mariadb:11.4, lma-python:3.12 and a legacy PHP image that carries Xdebug
(`lma env demo-targets --build`; another tag via LMA_TRACE_IMAGE, e.g. lma-php:5.6-phx).
The graph write test also needs Neo4j (`make up`).

Records the demo checkout with Xdebug traces for real: the dynamic dispatch
`$handler($order_id)` settles to notify_by_email / notify_by_sms per case, every static edge
of the endpoint is seen, and tracing changes no recorded response."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lma.config import get_settings
from lma.envresolver.resolve import image_present
from lma.graph.build import build_project
from lma.graph.runtime import GraphView, compare, write_runtime
from lma.graph.store import GraphStore
from lma.ingest.manifest import load_manifest
from lma.ir import EdgeKind
from lma.modeb.run import ModeBConfig
from lma.modeb.trace import record_traced, xdebug_major

pytestmark = pytest.mark.integration
ROOT = Path(__file__).parents[2]
IMAGE = os.environ.get("LMA_TRACE_IMAGE", "lma-php:5.6")
NEEDED = ("mariadb:11.4", "lma-python:3.12", IMAGE)


def _ready() -> bool:
    return all(image_present(i) for i in NEEDED) and xdebug_major(IMAGE) is not None


@pytest.mark.skipif(not _ready(), reason=f"needs {NEEDED} with Xdebug in {IMAGE}")
async def test_traced_checkout_settles_the_dynamic_dispatch() -> None:
    m = load_manifest(ROOT / "demo-targets" / "manifest.yaml")
    cfg = ModeBConfig(only={"/checkout.php"}, phpstan=False, rector=False, legacy_image=IMAGE)
    r = await record_traced(m, "shop-web", cfg, log=lambda *a: None, run_tag="phx-it-")
    [e] = r["endpoints"]
    assert e["tracing_changed_behaviour"]["identical"] == e["cases"] > 0
    assert e["cases_without_trace"] == []
    assert e["static_edges"] == 4 and e["confirmed"] == 4
    [s] = e["settled"]
    assert s["unresolved"]["site"] == "lib/notify.php:5"
    by_target = {t["dst"]: set(t["cases"]) for t in s["targets"]}
    assert set(by_target) == {
        "Function:shop-web:notify_by_email",
        "Function:shop-web:notify_by_sms",
    }
    assert "session-1" in by_target["Function:shop-web:notify_by_sms"]
    assert (
        not by_target["Function:shop-web:notify_by_email"]
        & by_target["Function:shop-web:notify_by_sms"]
    )
    assert e["missing"] == []


async def test_runtime_facts_written_through_the_graph_store() -> None:
    """Neo4j: confirmed edges get `runtime-confirmed`, the settled targets become CALLS edges,
    the UNRESOLVED edge stays and lists them. Own project name; deleted afterwards."""
    store = GraphStore.from_settings(get_settings())
    try:
        await store.check()
    except Exception:
        await store.close()
        pytest.skip("Neo4j not reachable (`make up`)")
    project = "phx-it-runtime"
    g, _ = build_project(load_manifest(ROOT / "demo-targets" / "manifest.yaml"))
    await store.replace_project(project, g)
    try:
        from lma.adapters.php.xdebug import parse_trace

        line = "5\t4\t0\t0\t0\tnotify_by_sms\t1\t\t/src/lib/notify.php\t5\n"
        head = (
            "3\t2\t0\t0\t0\tplace_order\t1\t\t/src/checkout.php\t20\n"
            "4\t3\t0\t0\t0\tnotify_customer\t1\t\t/src/checkout.php\t15\n"
        )
        rep = compare(
            GraphView.from_ir("shop-web", g),
            {"session-1": parse_trace(head + line, "case-session-1.xt")},
            run_id="it",
            scope_files=["checkout.php", "lib/notify.php"],
        )
        out = await write_runtime(store, project, rep)
        assert out == {"confirmed": 2, "settled_edges": 1, "unresolved_marked": 1}
        _, edges = await store.export_project(project)
        calls = {(e["src"], e["dst"]): e for e in edges if e["type"] == EdgeKind.CALLS.value}
        new = calls[("Function:shop-web:notify_customer", "Function:shop-web:notify_by_sms")]
        assert new["confidence"] == "runtime-confirmed" and new["rt_cases"] == ["session-1"]
        assert new["settles"] == "Function:shop-web:?$handler" and new["ev_line_start"] == 5
        conf = calls[("Function:shop-web:place_order", "Function:shop-web:notify_customer")]
        assert conf["confidence"] == "runtime-confirmed" and conf["rt_prior_confidence"] == "static"
        unres = [e for e in edges if e["type"] == "UNRESOLVED"]
        assert len(unres) == 1 and unres[0]["rt_targets"] == ["Function:shop-web:notify_by_sms"]
        never = calls[("Function:shop-web:place_order", "Function:shop-web:db_connect")]
        assert never["confidence"] == "static"  # not observed here: kept as it was
        email = ("Function:shop-web:notify_customer", "Function:shop-web:notify_by_email")
        assert email not in calls  # not observed in this trace: not added
    finally:
        await store.delete_project(project)
        await store.close()
