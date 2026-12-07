"""Mode B parts that need no Docker: spec, cases, seed, comparison, guards, tools, skeleton."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest
from lma.modeb.compare import compare_all, compare_case
from lma.modeb.run import (
    SKELETON,
    changed_since,
    guards,
    legacy_hashes,
    output_repo,
    perf,
    visible_spec,
)
from lma.modeb.spec import build_spec, endpoints, make_cases, seed_rows, table_columns
from lma.modeb.tools import ModeBTools

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def demo() -> Any:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml")
    g, _ = build_project(m)
    return m, g


def _spec(demo: Any, repo: str) -> Any:
    m, g = demo
    r = next(x for x in m.repos if x.name == repo)
    (route, script, pat), *_ = endpoints(g, repo)
    s = build_spec(m.project, repo, m.repo_root(r), g, route, script, pat)
    s.cases = make_cases(s)
    return s


def test_spec_facts_for_the_invoice_endpoint(demo: Any) -> None:
    s = _spec(demo, "billing-api")
    assert (s.route, s.script, s.pattern) == ("/api/invoice", "api/invoice.php", "^api/invoice/?$")
    assert s.inputs == {"POST": ["order_id"]} and s.int_inputs == ["order_id"]
    assert s.reads == ["orders"] and s.writes == ["invoices"]
    assert s.response == "json" and s.database == "shop"
    assert s.files == ["api/invoice.php", "inc/db.php"]  # __DIR__ include followed
    assert not s.unsupported
    hidden = [c for c in s.cases if c.hidden]
    assert 0 < len(hidden) < len(s.cases)
    assert any(c.form.get("order_id") == "2x" for c in s.cases)  # PHP juggling case


def test_session_and_http_endpoints_are_primed_and_stubbed(demo: Any) -> None:
    s = _spec(demo, "shop-web")
    assert s.session and not s.unsupported  # no longer gated
    assert s.session_values == {"notify_channel": ["email", "sms"], "user_id": ["1", "2"]}
    assert [st["host"] for st in s.stubs] == ["billing.internal"] and s.mail
    assert {c.id for c in s.cases} >= {"session-1", "no-session"}


def test_seed_is_synthetic_and_consistent() -> None:
    cols = table_columns((ROOT / "demo-targets/db/schema.sql").read_text())
    assert list(cols) == ["users", "orders", "invoices"]
    rows = seed_rows(cols)
    assert len(rows) == 9
    assert all(r.startswith("INSERT INTO `") for r in rows)
    assert "user1@example.test" in rows[0]


REC = {
    "id": "c1",
    "status": 200,
    "content_type": "application/json",
    "location": None,
    "body": '{"invoice_id":"4"}',
    "db_diff": {"invoices": {"added": [{"id": 4}], "removed": []}},
}


def test_compare_is_strict_on_json_types_and_db_changes() -> None:
    assert compare_case(REC, dict(REC)) == []
    assert compare_case(REC, REC | {"body": '{"invoice_id": "4"}'}) == []  # whitespace-free JSON
    probs = compare_case(REC, REC | {"body": '{"invoice_id":4}'})
    assert probs and "JSON body" in probs[0]
    assert compare_case(REC, REC | {"db_diff": {}})[0].startswith("database")
    html = REC | {"content_type": "text/html", "body": "<p>at 2026-01-01 10:00:00</p>"}
    assert compare_case(html, html | {"body": "<p>at  2027-02-02 11:11:11</p>"}) == []
    res = compare_all([REC | {"hidden": True}], [REC | {"body": "{}"}])
    assert res["hidden_failed"] == ["c1"] and not res["responses_ok"] and res["db_ok"]


def test_guards_catch_hard_coding_missing_writes_and_overfit(demo: Any) -> None:
    s = _spec(demo, "billing-api")
    rec = {"results": [{"id": "a", "body": '{"invoice_id":"4"}'}]}
    ok_code = "INSERT INTO invoices ..."
    assert guards(s, rec, ok_code, {"hidden_failed": [], "visible_failed": []}) == []
    fired = guards(
        s, rec, 'return \'{"invoice_id":"4"}\'', {"hidden_failed": ["h"], "visible_failed": []}
    )
    assert any("hard-coded" in f for f in fired)
    assert any("never mentions" in f for f in fired)
    assert any("overfit" in f for f in fired)


def test_perf_rung() -> None:
    rep = {"cases": [{"ms_legacy": 10.0, "ms_new": 5.0}, {"ms_legacy": 12.0, "ms_new": 6.0}]}
    assert perf(rep, 1.5)[0]
    assert not perf({"cases": [{"ms_legacy": 1.0, "ms_new": 500.0}]}, 1.5)[0]


def test_output_repo_skeleton_and_tools(tmp_path: Path, demo: Any) -> None:
    m, _ = demo
    m2 = load_manifest(ROOT / "demo-targets/manifest.yaml", tmp_path)
    out = output_repo(m2, "billing-api")
    assert all((out / rel).is_file() for rel in SKELETON)
    assert (out / ".git").is_dir() and output_repo(m2, "billing-api") == out  # idempotent
    s = _spec(demo, "billing-api")
    rec = {
        "results": [{"id": c.id, "hidden": c.hidden, "body": "x"} for c in s.cases],
        "seed": [],
        "tables": [],
    }
    vis = visible_spec(s, rec)
    assert all(not c["hidden"] for c in vis["cases"])
    assert all(not r["hidden"] for r in vis["recorded"])
    legacy = m.repo_root(next(r for r in m.repos if r.name == "shop-web"))
    t = ModeBTools(legacy, out, vis, check=lambda: {"ok": True}, replay=lambda: {"passed": 0})
    assert "only write" in t.call("write_file", {"path": "main.py", "content": "x"})["error"]
    assert "bad path" in t.call("write_file", {"path": "../x.py", "content": "x"})["error"]
    assert t.call("write_file", {"path": "app/routes/a.py", "content": "router = None\n"})["bytes"]
    cfg = t.call("read_file", {"path": "config.php"})
    assert "Sh0p-Demo-Pa55!" not in cfg["text"]  # redacted before any model sees it
    assert (
        "REDACTED"
        in t.call("write_file", {"path": "app/x.py", "content": "[REDACTED:secret]"})["error"]
    )
    assert t.call("read_spec", {})["spec"]["route"] == "/api/invoice"


def test_catchup_hashes_find_changed_legacy_files(demo: Any, tmp_path: Path) -> None:
    m, _ = demo
    s = _spec(demo, "billing-api")
    root = m.repo_root(next(r for r in m.repos if r.name == "billing-api"))
    now = legacy_hashes(root, s)
    assert set(now) == {"api/invoice.php", "inc/db.php"}
    assert changed_since(None, now) is None  # never ported: nothing to compare with
    assert changed_since({"legacy_files": now}, now) == []
    old = now | {"inc/db.php": "0" * 64}
    assert changed_since({"legacy_files": old}, now) == ["inc/db.php"]


def test_boundaries_add_seed_rows_and_cases() -> None:
    from lma.modeb.spec import _BOUNDARY, _COMMENT, EndpointSpec

    code = _COMMENT.sub(
        "",
        "$s = $t > 100 ? 'a' : 'b'; // < 7 is a comment\n"
        "$x = array('k' => 5); $o->p; if (250.5 <= $y) {}",
    )
    assert [a or b for a, b in _BOUNDARY.findall(code)] == ["100", "250.5"]
    cols = {"orders": [("id", "INT"), ("user_id", "INT"), ("total", "DECIMAL(10,2)")]}
    rows = seed_rows(cols, boundaries=["100"])
    assert len(rows) == 5
    assert rows[3].endswith("VALUES (4, 1, 100.00)") and rows[4].endswith("VALUES (5, 2, 100.01)")
    s = EndpointSpec("p", "r", "/x", "x.php", "^x$", "ANY", inputs={"POST": ["id"]})
    s.boundaries = ["100"]
    cases = {c.id: c for c in make_cases(s)}
    assert cases["post-b0a"].form == {"id": "4"} and cases["post-b0b"].form == {"id": "5"}
    assert cases["post-0"].hidden is False and cases["post-2"].hidden is True  # unchanged
