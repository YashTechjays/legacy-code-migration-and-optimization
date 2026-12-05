"""Hotspots (lma/planning/hotspots.py) and git churn (lma/ingest/churn.py)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from lma.adapters.dotnet.adapter import convert
from lma.adapters.dotnet.projects import load_projects, parse_solution, to_ir
from lma.ingest.churn import FileChurn, file_churn, parse_numstat
from lma.planning.hotspots import hotspots, percentile_ranks, strongly_connected

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"
ROOT = FIX / "legacy-solution"
R = "shop"


def _graph():  # type: ignore[no-untyped-def]
    g = convert(R, json.loads((FIX / "legacy-solution.sidecar.json").read_text())).graph
    g.merge(to_ir(R, load_projects(ROOT, parse_solution(ROOT, "Shop.sln"))))
    return g


def test_tarjan_cycles_and_self_loops() -> None:
    edges = {"a": {"b"}, "b": {"c", "a"}, "c": {"c"}, "d": set()}
    assert sorted(strongly_connected("abcd", edges)) == [["a", "b"], ["c"], ["d"]]
    chain = {str(i): {str(i + 1)} for i in range(5000)}  # deep: no recursion limit
    assert len(strongly_connected(chain.keys() | {"5000"}, chain)) == 5001


def test_percentile_ranks() -> None:
    assert percentile_ranks([1, 1, 1]) == [0.0, 0.0, 0.0]
    assert percentile_ranks([0, 5, 10]) == [0.0, 0.5, 1.0]
    assert percentile_ranks([0, 1, 1]) == [0.0, 0.75, 0.75]


def test_fixture_hotspots_without_churn() -> None:
    res = hotspots(_graph(), repo=R)
    by = {c.name: c for c in res.classes}
    assert res.cycles == [["Shop.Core.DiscountPolicy", "Shop.Core.PriceCalculator"]]
    assert by["Shop.Core.PriceCalculator"].scc_size == 2
    assert by["Shop.Core.PriceCalculator"].fan_in == 2  # DiscountPolicy, Checkout
    assert by["Shop.Data.OrderStore"].fan_in == 2  # Checkout, OrderService
    assert by["Shop.Web.Checkout"].fan_out == 3  # PriceCalculator, Text, OrderStore
    assert by["Shop.Web.Checkout"].module == "Shop.Web"
    assert res.metrics == ["fan_in", "fan_out", "scc_size"] and not res.churn_measured
    assert by["Shop.Core.Order"].churn_commits is None  # not measured is not zero
    assert res.classes[0].name == "Shop.Core.PriceCalculator" and res.classes[0].review
    assert [c.score for c in res.classes] == sorted((c.score for c in res.classes), reverse=True)


def test_churn_changes_the_ranking() -> None:
    churn = {"Shop.Core/Order.cs": FileChurn(commits=40, added=300, deleted=100)}
    res = hotspots(_graph(), repo=R, churn=churn, churn_measured=True)
    by = {c.name: c for c in res.classes}
    assert "churn_commits" in res.metrics
    assert (by["Shop.Core.Order"].churn_commits, by["Shop.Core.Order"].churn_lines) == (40, 400)
    assert by["Shop.Core.Order"].score > 0


def test_parse_numstat() -> None:
    text = (
        "\x1eaaa\t1700000000\n\n3\t1\tsrc/A.cs\n-\t-\tsrc/logo.png\n2\t0\tother/B.cs\n"
        "\x1ebbb\t1700000100\n\n1\t1\tsrc/A.cs\n"
    )
    files, commits = parse_numstat(text, "src")
    assert commits == 2 and set(files) == {"A.cs", "logo.png"}
    assert (files["A.cs"].commits, files["A.cs"].added, files["A.cs"].deleted) == (2, 4, 2)
    assert files["A.cs"].last == 1700000100 and files["logo.png"].lines == 0


def _git(args: list[str], cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)  # noqa: S603,S607


def test_file_churn_real_repo_and_shallow(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(["init", "-q"], repo)
    for i in range(3):
        (repo / "a.cs").write_text("x\n" * (i + 1))
        _git(["add", "."], repo)
        _git(
            ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", f"c{i}"],
            repo,
        )
    c = file_churn(repo)
    assert c.measured and c.commits == 3 and c.files["a.cs"].commits == 3
    shallow = tmp_path / "s"
    _git(["clone", "-q", "--depth", "1", f"file://{repo}", str(shallow)], tmp_path)
    s = file_churn(shallow)
    assert not s.measured and "shallow" in s.reason and s.files == {}
