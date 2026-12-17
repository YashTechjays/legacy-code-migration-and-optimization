"""Week 3 eval set and metrics (lma/evals/dev/week3.yaml, lma/evals/metrics.py). Offline."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from lma.evals.golden import Case, citation_precision, link_found, link_recall, load_cases
from lma.evals.metrics import (
    aggregate,
    case_metrics,
    common_subset,
    markdown_tables,
    merge_runs,
    summarise_run,
)

ROOT = Path(__file__).resolve().parents[2]
WEEK3 = ROOT / "lma" / "evals" / "dev" / "week3.yaml"
CASES = {c.id: c for c in load_cases(WEEK3)}
TAGS = {"cross-repo", "trace", "unknown", "optimize", "guardrail", "negative", "real"}

# repo name -> checkout dir (relative to the workspace root, or the repo for demo-targets)
WS = Path(os.environ.get("LMA_WORKSPACE_ROOT", ROOT / "workspaces"))
OSC = WS / "oscommerce" / "oscommerce2@v2.3.4" / "catalog"
ESHOP = WS / "eshop-legacy" / "eShopModernizing@main"
REPOS = {
    "demo": {r: ROOT / "demo-targets" / r for r in ("shop-web", "billing-api", "reports")},
    "oscommerce": {"storefront": OSC, "admin": OSC / "admin", "install": OSC / "install"},
    "eshop-legacy": {"eshop-mvc": ESHOP / "eShopLegacyMVCSolution",
                     "eshop-webforms": ESHOP / "eShopLegacyWebFormsSolution",
                     "eshop-ntier": ESHOP / "eShopLegacyNTier"},
    "orchard": {"orchard": WS / "orchard" / "Orchard@dev"},
}  # fmt: skip


def test_week3_set_shape() -> None:
    assert len(CASES) >= 50  # Week 3 brief: 50+ questions with ground truth
    assert {c.project for c in CASES.values()} >= {"demo", "oscommerce", "eshop-legacy"}
    assert {t for c in CASES.values() for t in c.tags} >= TAGS
    assert set(load_cases(ROOT / "lma" / "evals" / "dev" / "golden.yaml")) <= set(CASES.values())
    assert sum("guardrail" in c.tags and "injection" in c.id for c in CASES.values()) >= 2
    for c in CASES.values():
        assert c.must_include or c.must_cite or c.must_not_include or c.expect_unknown, c.id
        for rx in (*c.must_include, *c.must_not_include, *(r for lk in c.links for r in lk)):
            re.compile(rx, re.IGNORECASE)
    assert sum(len(c.links) for c in CASES.values()) >= 20


def test_ground_truth_paths_exist_in_the_source() -> None:
    """Every must_cite / may_cite path is a real file or folder in the checkout (the
    ground truth was written from the source; this catches typos). Skips projects whose
    checkout is not on this machine (workspaces/ is gitignored)."""
    checked = 0
    for c in CASES.values():
        roots = REPOS[c.project]
        for p in (*c.must_cite, *c.may_cite):
            repo, _, rel = p.partition("/")
            assert repo in roots, (c.id, p)
            if not roots[repo].is_dir():
                continue
            assert (roots[repo] / rel).exists(), (c.id, p)
            checked += 1
    if not checked:
        pytest.skip("no checkouts available")


def test_citation_precision_counts_distinct_paths_against_the_relevant_set() -> None:
    c = Case("x", "demo", "q", must_cite=("shop-web/checkout.php",), may_cite=("reports/sql/",))
    text = (
        "a [shop-web/checkout.php:L12-L12] b [shop-web/checkout.php:L14-L14]\n"
        "c [reports/sql/v_monthly_revenue.sql:L9-L9] d [billing-api/inc/db.php:L2-L8]"
    )
    res = citation_precision(c, text)
    assert res is not None
    ratio, off = res
    assert (ratio.hit, ratio.total, ratio.rate) == (2, 3, 0.667)
    assert off == ["billing-api/inc/db.php"]
    assert citation_precision(Case("y", "demo", "q"), text) is None  # no relevant set
    empty = citation_precision(c, "no citations at all")
    assert empty is not None and empty[0].rate is None


def test_link_needs_both_ends_close_together() -> None:
    link = ("request_invoice", "/api/invoice")
    assert link_found(link, "- request_invoice() POSTs to http://billing.internal/api/invoice")
    assert link_found(link, "- request_invoice() [cite]\n  - posts to /api/invoice")
    far = "request_invoice()\n" + "x\n" * 5 + "/api/invoice"
    assert not link_found(link, far)
    c = Case("x", "demo", "q", links=(link, ("create_invoice", r"\binvoices\b")))
    res = link_recall(c, "request_invoice -> /api/invoice")
    assert res is not None and (res[0].hit, res[0].total, res[1]) == (1, 2, [1])
    assert link_recall(Case("y", "demo", "q"), "anything") is None


def test_load_cases_rejects_a_one_ended_link(tmp_path: Path) -> None:
    f = tmp_path / "bad.yaml"
    f.write_text("cases:\n  - {id: a, project: p, question: q, links: [[only]]}\n")
    with pytest.raises(ValueError, match="two ends"):
        load_cases(f)


def _row(case: Case, answer: str, accepted: bool, cost: float, seconds: float) -> dict[str, object]:
    return {"id": case.id, "project": case.project, "tags": list(case.tags), "cost_usd": cost,
            "seconds": seconds, "tokens": 100, "agent": case_metrics(case, answer, accepted),
            "baseline": case_metrics(case, "", None)}  # fmt: skip


def test_aggregate_and_markdown() -> None:
    inv = CASES["demo-invoice-endpoint"]
    good = ("- `request_invoice()` posts to /api/invoice [shop-web/lib/billing.php:L3-L3]\n"
            "- `create_invoice()` writes invoices [billing-api/api/invoice.php:L9-L9]")  # fmt: skip
    bad = "- something else [reports/crontab:L2-L2]"
    rows = [_row(inv, good, True, 0.10, 10.0), _row(CASES["demo-cron"], bad, True, 0.30, 30.0)]
    a = aggregate(rows, "agent")  # type: ignore[arg-type]
    assert (a["passed"], a["cases"]) == (1, 2)
    assert a["citation_precision"] == {"hit": 3, "total": 3, "rate": 1.0}
    assert a["link_recall"] == {"hit": 1, "total": 1, "rate": 1.0}
    assert a["cost_usd"] == 0.4 and a["latency_s"]["median"] == 20.0
    b = aggregate(rows, "baseline")  # type: ignore[arg-type]
    assert "cost_usd" not in b and b["link_recall"]["hit"] == 0
    m = summarise_run(rows)  # type: ignore[arg-type]
    assert m["by_tag"]["cross-repo"]["agent"]["passed"] == 1
    md = markdown_tables([{"label": "claude-x", "metrics": m}])
    assert "| claude-x | 1/2 (50%) | 100% (3/3) | 100% (1/1) | 0.40 |" in md
    assert "no-agent baseline" in md and "### By tag" in md


def test_merge_runs_and_common_subset() -> None:
    inv, cron = CASES["demo-invoice-endpoint"], CASES["demo-cron"]
    a1 = {"label": "m1", "cases": [_row(inv, "", True, 0.1, 1.0)]}
    a2 = {"label": "m1", "cases": [_row(cron, "", True, 0.2, 2.0)]}
    b = {"label": "m2", "cases": [_row(cron, "", True, 0.5, 5.0)]}
    runs = merge_runs([a1, b, a2])
    assert [r["label"] for r in runs] == ["m1", "m2"]
    assert runs[0]["metrics"]["overall"]["agent"]["cases"] == 2
    common = common_subset(runs)
    assert [len(r["cases"]) for r in common] == [1, 1]
    assert common[0]["metrics"]["overall"]["agent"]["cost_usd"] == 0.2
    with pytest.raises(ValueError, match="more than one file"):
        merge_runs([a1, a1])
