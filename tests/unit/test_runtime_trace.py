"""Xdebug trace parser, mapping of observed calls to the graph, and the graph update.
Fixture traces were recorded with lma-php:5.6 (Xdebug 2.5.5) and lma-php:8.3 (Xdebug 3.5.3)
on tests/fixtures/php/xdebug/src/t.php."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from lma.adapters.php.xdebug import parse_trace, parse_trace_file
from lma.graph.build import build_project
from lma.graph.runtime import GraphView, compare, write_runtime
from lma.ingest.manifest import load_manifest
from lma.ir import EdgeKind
from lma.modeb.trace import case_file, xdebug_args

FIX = Path(__file__).parents[1] / "fixtures" / "php" / "xdebug"
DEMO = Path(__file__).parents[2] / "demo-targets"


@pytest.fixture(scope="module")
def view() -> GraphView:
    g, _ = build_project(load_manifest(FIX / "manifest.yaml"))
    return GraphView.from_ir("t", g)


@pytest.mark.parametrize("version", ["5.6", "8.3"])
def test_parser_reads_both_xdebug_versions(version: str) -> None:
    calls = parse_trace_file(FIX / f"xdebug-{version}.xt")
    user = [(c.name, c.call_file, c.call_line) for c in calls if c.user]
    assert ("require", "/lma/router.php", 4) in user
    assert [u for u in user if u[1] == "t.php"] == [
        ("K->m", "t.php", 27),
        ("a", "t.php", 17),
        ("b_one", "t.php", 5),
        ("K::s", "t.php", 27),
    ]
    req = next(c for c in calls if c.name == "require")
    assert req.include_file == "t.php" and req.is_include
    a = next(c for c in calls if c.name == "a")
    assert a.def_file == "t.php"  # its child (b_one) was called from t.php
    assert calls[a.parent or 0].name == "K->m"


def test_parser_skips_noise_and_keeps_trace_lines() -> None:
    text = (
        "Version: 3.5.3\nFile format: 4\nTRACE START [x]\n"
        "2\t1\t0\t0.1\t10\tf\t1\t\t/src/x.php\t3\t0\n"
        "2\t1\t1\t0.2\t10\n"
        "2\t1\tR\t\t\tNULL\n"
        "3\t2\t0\t0.1\t10\tbroken\t1\t\t/src/x.php\n"  # truncated record
        "\t\t\t0.3\t8\nTRACE END [x]\n"
    )
    calls = parse_trace(text, "c.xt")
    assert [(c.name, c.trace_line, c.call_file) for c in calls] == [("f", 4, "x.php")]


@pytest.mark.parametrize("version", ["5.6", "8.3"])
def test_confirm_and_settle_from_fixture_trace(view: GraphView, version: str) -> None:
    traces = {"c1": parse_trace_file(FIX / f"xdebug-{version}.xt")}
    r = compare(view, traces, run_id="r1", scope_files=["t.php"])
    assert r["static_edges"] == 3 and r["confirmed"] == 3 and r["confirmed_share"] == 1.0
    assert {(c["src"], c["dst"]) for c in r["confirmed_edges"]} == {
        ("Function:t:t.php#main", "Function:t:K::m"),
        ("Function:t:t.php#main", "Function:t:K::s"),
        ("Function:t:K::m", "Function:t:a"),
    }
    # the dynamic call `$h(1)` in a() settles to b_one, with case, trace file and line
    [s] = r["settled"]
    assert s["unresolved"]["src"] == "Function:t:a" and s["unresolved"]["site"] == "t.php:5"
    [t] = s["targets"]
    assert t["dst"] == "Function:t:b_one" and t["cases"] == ["c1"]
    assert t["trace"] == f"xdebug-{version}.xt" and t["trace_line"] > 0
    assert r["missing"] == [] and r["not_observed"] == [] and r["unsettled"] == []
    # LMA's own router frame is not attributed to the legacy code
    assert all("router" not in str(u) for u in r["unmapped"])


def test_not_observed_is_reported_never_dropped(view: GraphView) -> None:
    calls = [c for c in parse_trace_file(FIX / "xdebug-8.3.xt") if c.name != "K::s"]
    r = compare(view, {"c1": calls, "c2": calls}, run_id="r1", scope_files=["t.php"])
    assert r["confirmed"] == 2 and r["static_edges"] == 3
    assert r["not_observed"] == [
        {"src": "Function:t:t.php#main", "dst": "Function:t:K::s", "site": "t.php:27",
         "note": "not observed in 2 case(s)"}
    ]  # fmt: skip


def test_negative_control_unknown_callee_is_a_missing_edge(view: GraphView) -> None:
    """A trace that calls a function the graph does not have, and a call the graph has no
    edge for: both are reported as missing, neither becomes an edge."""
    text = (FIX / "xdebug-8.3.xt").read_text()
    extra = (
        "4\t90\t0\t0.1\t1\tghost_fn\t1\t\t/src/t.php\t17\t0\n"  # not in the graph at all
        "3\t91\t0\t0.1\t1\tb_one\t1\t\t/src/t.php\t27\t0\n"  # main -> b_one: no edge
    )
    calls = parse_trace(text.replace("TRACE END", extra + "TRACE END"), "neg.xt")
    r = compare(view, {"neg": calls}, run_id="r1", scope_files=["t.php"])
    missing = {(m["src"], m["callee_name"], m["reason"]) for m in r["missing"]}
    assert missing == {
        ("Function:t:K::m", "ghost_fn", "callee not in the graph"),
        ("Function:t:t.php#main", "b_one", "no edge in the graph"),
    }
    assert len(r["settled"]) == 1  # only the real dynamic site
    assert all(t["dst"] != "Function:t:b_one" or s["unresolved"]["src"] == "Function:t:a"
               for s in r["settled"] for t in s["targets"])  # fmt: skip


def test_demo_dispatch_settles_per_channel() -> None:
    """The demo checkout's `$handler($order_id)` (notify.php:5) settles to notify_by_email
    and notify_by_sms, each with the case that triggered it."""
    g, _ = build_project(load_manifest(DEMO / "manifest.yaml"))
    v = GraphView.from_ir("shop-web", g)

    def trace(target: str) -> str:
        return (
            "2\t1\t0\t0\t0\trequire\t1\t/src/checkout.php\t/lma/router.php\t20\n"
            "3\t2\t0\t0\t0\tplace_order\t1\t\t/src/checkout.php\t20\n"
            "4\t3\t0\t0\t0\tnotify_customer\t1\t\t/src/checkout.php\t15\n"
            f"5\t4\t0\t0\t0\t{target}\t1\t\t/src/lib/notify.php\t5\n"
        )

    traces = {
        "s-email": parse_trace(trace("notify_by_email"), case_file("s-email")),
        "s-sms": parse_trace(trace("notify_by_sms"), case_file("s-sms")),
    }
    r = compare(v, traces, run_id="r1", scope_files=["checkout.php", "lib/notify.php"])
    [s] = r["settled"]
    assert s["unresolved"]["site"] == "lib/notify.php:5"
    assert {(t["dst"], tuple(t["cases"])) for t in s["targets"]} == {
        ("Function:shop-web:notify_by_email", ("s-email",)),
        ("Function:shop-web:notify_by_sms", ("s-sms",)),
    }
    assert ("Function:shop-web:place_order", "Function:shop-web:notify_customer") in {
        (c["src"], c["dst"]) for c in r["confirmed_edges"]
    }


class FakeStore:
    def __init__(self) -> None:
        self.calls: list[tuple[str, EdgeKind, list[dict[str, Any]]]] = []

    async def set_edge_props(self, p: str, kind: EdgeKind, rows: list[dict[str, Any]]) -> int:
        self.calls.append(("set", kind, rows))
        return len(rows)

    async def merge_edges(self, p: str, kind: EdgeKind, rows: list[dict[str, Any]]) -> int:
        self.calls.append(("merge", kind, rows))
        return len(rows)


async def test_write_runtime_only_writes_observed_facts(view: GraphView) -> None:
    text = (FIX / "xdebug-5.6.xt").read_text()
    extra = "4\t90\t0\t0.1\t1\tghost_fn\t1\t\t/src/t.php\t17\n"
    calls = parse_trace(text.replace("TRACE END", extra + "TRACE END"), "c1.xt")
    r = compare(view, {"c1": calls}, run_id="run9", scope_files=["t.php"])
    store = FakeStore()
    out = await write_runtime(store, "phx-unit", r)  # type: ignore[arg-type]
    assert out == {"confirmed": 3, "settled_edges": 1, "unresolved_marked": 1}
    conf = next(c for c in store.calls if c[0] == "set" and c[1] is EdgeKind.CALLS)
    assert all(row["props"]["confidence"] == "runtime-confirmed" for row in conf[2])
    assert {row["props"]["rt_run"] for row in conf[2]} == {"run9"}
    [new] = next(c for c in store.calls if c[0] == "merge")[2]
    assert new["dst"] == "Function:t:b_one" and new["props"]["settles"] == "Function:t:?$h"
    assert new["props"]["confidence"] == "runtime-confirmed" and new["props"]["rt_cases"] == ["c1"]
    assert new["props"]["ev_path"] == "t.php" and new["props"]["ev_line_start"] == 5
    written = {row["dst"] for c in store.calls for row in c[2]}
    assert not any("ghost" in d for d in written)  # missing edges are never written
    assert not any(c[0] == "delete" for c in store.calls)


def test_xdebug_settings_per_major() -> None:
    three = " ".join(xdebug_args(3))
    assert "xdebug.mode=trace" in three and "xdebug.trace_format=1" in three
    assert "xdebug.var_display_max_data=0" in three
    two = " ".join(xdebug_args(2))
    assert "xdebug.collect_params=0" in two and "xdebug.overload_var_dump=0" in two
    assert "xdebug.mode" not in two
    assert case_file("post-1 /x") == "case-post-1__x.xt"
