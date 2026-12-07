"""Triage (lma/planning/triage.py) on the fixture solution, from the recorded semantic-mode
output: buckets, measured percentages and human-review flags as EXPECTED.md states them."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from lma.adapters.dotnet.projects import load_projects, parse_solution
from lma.paths.b1_dotnet10 import load_triage_rules
from lma.planning.triage import ProjectTriage, Thresholds, bucket_for, triage_projects

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
ROOT = FIX / "legacy-solution"
SEM = json.loads((FIX / "legacy-solution.semantic.json").read_text())
R = "shop"


@pytest.fixture(scope="module")
def result() -> dict[str, ProjectTriage]:
    projects = load_projects(ROOT, parse_solution(ROOT, "Shop.sln"))
    out = triage_projects(
        R,
        ROOT,
        projects,
        SEM,
        load_triage_rules(),
        Thresholds(),
        missing_packages={"Shop.Web": ["Newtonsoft.Json 13.0.3"]},
        portable=lambda _pkg: None,
    )
    return {t.name: t for t in out}


@pytest.mark.parametrize(
    ("name", "lines", "bucket", "human"),
    [
        ("Shop.Core", (0, 0, 41), "reuse", False),  # 41: the Round overload added (D28)
        ("Shop.Data", (0, 26, 5), "refactor", False),
        ("Shop.Web", (25, 10, 7), "rewrite", True),
        ("Shop.Services", (15, 6, 0), "rewrite", True),
    ],
)
def test_buckets_and_measured_lines(
    result: dict[str, ProjectTriage],
    name: str,
    lines: tuple[int, int, int],
    bucket: str,
    human: bool,
) -> None:
    t = result[name]
    assert (t.lines["rewrite"], t.lines["refactor"], t.lines["reuse"]) == lines
    assert t.bucket == bucket and t.needs_human is human
    assert abs(sum(t.pct.values()) - 100.0) <= 0.1


def test_percentages(result: dict[str, ProjectTriage]) -> None:
    assert result["Shop.Core"].pct == {"rewrite": 0.0, "refactor": 0.0, "reuse": 100.0}
    assert result["Shop.Data"].pct["refactor"] == 83.9
    assert result["Shop.Web"].pct["rewrite"] == 59.5
    assert result["Shop.Services"].pct["rewrite"] == 71.4


def test_reasons_carry_evidence(result: dict[str, ProjectTriage]) -> None:
    web = result["Shop.Web"]
    tags = {r.tag: r for r in web.reasons}
    assert tags["webforms"].cls == "rewrite" and tags["webforms"].lines == 25
    assert "Shop.Web/Checkout.aspx.cs:L11" in tags["webforms"].examples
    assert {"webforms", "binary-reference"} <= set(web.human_reasons)
    assert any("Acme.Legacy" in h for h in web.human_notes)
    data = {r.tag for r in result["Shop.Data"].reasons}
    assert {"sqlclient", "config"} <= data
    assert result["Shop.Services"].human_reasons == ["wcf-server"]


def test_bind_coverage_and_confidence(result: dict[str, ProjectTriage]) -> None:
    web = result["Shop.Web"]
    assert web.bind_coverage is not None and web.bind_coverage < 1.0
    assert web.confidence == "low"  # unbound names + a package that was not restored
    assert web.missing_packages == ["Newtonsoft.Json 13.0.3"]
    for name in ("Shop.Core", "Shop.Data", "Shop.Services"):
        assert result[name].bind_coverage == 1.0 and result[name].confidence == "high"


def test_method_tags_for_the_graph(result: dict[str, ProjectTriage]) -> None:
    tags = result["Shop.Web"].function_tags
    assert "webforms" in tags[f"Function:{R}:Shop.Web.Checkout::Page_Load(object,EventArgs)"]
    core = result["Shop.Core"].function_tags
    assert core[f"Function:{R}:Shop.Core.PriceCalculator::Total(Order)"] == []
    # one entry per overload, keyed by the same id as the graph node
    assert {f"Function:{R}:Shop.Core.PriceCalculator::Round(decimal)",
            f"Function:{R}:Shop.Core.PriceCalculator::Round(decimal,int)"} <= set(core)  # fmt: skip


def test_thresholds() -> None:
    th = Thresholds()
    assert bucket_for({"rewrite": 50.0, "refactor": 0.0, "reuse": 50.0}, 10, th) == "rewrite"
    # under 5% changed in total is reuse; a little Web Forms is still flagged by needs_human
    assert bucket_for({"rewrite": 4.9, "refactor": 0.0, "reuse": 95.1}, 10, th) == "reuse"
    assert bucket_for({"rewrite": 0.0, "refactor": 5.0, "reuse": 95.0}, 10, th) == "refactor"
    assert bucket_for({"rewrite": 0.0, "refactor": 4.9, "reuse": 95.1}, 10, th) == "reuse"
    assert bucket_for({"rewrite": 0.0, "refactor": 0.0, "reuse": 0.0}, 0, th) == "no-code"
    strict = Thresholds(rewrite_pct=80.0)
    assert bucket_for({"rewrite": 59.5, "refactor": 23.8, "reuse": 16.7}, 42, strict) == "refactor"


def test_deterministic(result: dict[str, ProjectTriage]) -> None:
    projects = load_projects(ROOT, parse_solution(ROOT, "Shop.sln"))
    again = triage_projects(
        R,
        ROOT,
        projects,
        SEM,
        load_triage_rules(),
        Thresholds(),
        missing_packages={"Shop.Web": ["Newtonsoft.Json 13.0.3"]},
        portable=lambda _pkg: None,
    )
    assert [t.as_dict() for t in again] == [result[t.name].as_dict() for t in again]


def test_missing_project_refs_lower_confidence() -> None:
    sem = copy.deepcopy(SEM)
    core = next(p for p in sem["projects"] if p["name"] == "Shop.Core")
    core["missing_project_refs"] = ["Shop.Gone"]
    projects = load_projects(ROOT, parse_solution(ROOT, "Shop.sln"))
    rules, th = load_triage_rules(), Thresholds()
    out = {t.name: t for t in triage_projects(R, ROOT, projects, sem, rules, th)}
    assert out["Shop.Core"].confidence == "low"
    assert "project reference(s) not compiled: Shop.Gone" in out["Shop.Core"].confidence_notes


@pytest.mark.parametrize(
    ("full", "cls", "tag"),
    [
        ("System.Web.UI.Page", "rewrite", "webforms"),
        ("System.Web.UI.TemplateControl", "rewrite", "webforms"),
        ("System.Web.UI.WebControls.GridView", "rewrite", "webforms"),
        # System.Web.UI utility types are not the Web Forms page model: mapped replacements
        ("System.Web.UI.HtmlTextWriter", "refactor", "system-web"),
        ("System.Web.UI.HtmlTextWriterTag", "refactor", "system-web"),
        ("System.Web.UI.OutputCacheLocation", "refactor", "system-web"),
    ],
)
def test_web_ui_page_model_vs_utility_types(full: str, cls: str, tag: str) -> None:
    c = load_triage_rules().classify_type(full, {"origin": "framework"}, lambda _p: None)
    assert (c.cls, c.tag) == (cls, tag)
