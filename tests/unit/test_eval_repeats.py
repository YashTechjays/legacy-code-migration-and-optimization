"""Repeat statistics, stratified sampling, scorer negative controls, eval-repeats CLI and the
skip path of `lma eval` (lma/evals/repeats.py, lma/evals/controls.py). Offline, fixed inputs."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog
from typer.testing import CliRunner

from lma.evals.controls import (
    WRONG_ANSWER,
    control_rows,
    fake_citations,
    survivors,
)
from lma.evals.golden import Case, load_cases
from lma.evals.repeats import (
    bootstrap,
    markdown,
    model_stats,
    repeat_report,
    stratified_sample,
    trials_by_case,
    wilson,
)

ROOT = Path(__file__).resolve().parents[2]
WEEK3 = load_cases(ROOT / "lma" / "evals" / "dev" / "week3.yaml")
D27 = ROOT / "docs" / "evidence" / "evals" / "week3"


def _row(cid: str, ok: bool, rep: int = 1, cost: float = 0.1, secs: float = 10.0,
         prec: tuple[int, int] | None = None) -> dict[str, Any]:  # fmt: skip
    precision = {"hit": prec[0], "total": prec[1]} if prec else None
    side = {"pass": ok, "failures": [] if ok else ["x"], "precision": precision, "links": None}
    return {"id": cid, "repeat": rep, "project": "p", "tags": [], "agent": side,
            "baseline": {**side, "pass": False}, "cost_usd": cost, "seconds": secs}  # fmt: skip


# A: right 3/3, B: right 2/3 (flaky), C: right 0/3.
TOY = [
    _row("A", True, 1, prec=(2, 2)), _row("B", True, 1, prec=(1, 2)), _row("C", False, 1),
    _row("A", True, 2, prec=(2, 2)), _row("B", False, 2, prec=(0, 2)), _row("C", False, 2),
    _row("A", True, 3, prec=(2, 2)), _row("B", True, 3, prec=(1, 2)), _row("C", False, 3),
]  # fmt: skip


def test_wilson_known_values() -> None:
    w = wilson(8, 10)
    assert w is not None and (round(w.low, 4), round(w.high, 4)) == (0.4902, 0.9433)
    lo0, hi_n = wilson(0, 5), wilson(5, 5)
    assert lo0 is not None and lo0.low == 0.0 and hi_n is not None and hi_n.high == 1.0
    assert wilson(0, 0) is None


def test_bootstrap_is_deterministic_and_degenerate_when_constant() -> None:
    groups = [[{"v": 1.0}], [{"v": 0.0}], [{"v": 1.0}]]

    def stat(rows: list[dict[str, Any]]) -> float:
        return sum(float(r["v"]) for r in rows) / len(rows)

    a, b = bootstrap(groups, stat, seed=7), bootstrap(groups, stat, seed=7)
    assert a == b and a is not None and 0.0 <= a.low <= 2 / 3 <= a.high <= 1.0
    flat = bootstrap([[{"v": 1.0}]] * 4, stat)
    assert flat is not None and (flat.low, flat.high) == (1.0, 1.0)
    assert bootstrap([], stat) is None


def test_model_stats_on_fixed_trials() -> None:
    trials = trials_by_case([{"label": "m", "cases": TOY}])["m"]
    s = model_stats(trials)
    acc = s["accuracy"]
    assert (s["cases"], s["trials"], s["k_min"], s["k_max"]) == (3, 9, 3, 3)
    assert acc["passed_trials"] == 5 and acc["mean"] == round(5 / 9, 4)
    assert [p["passed"] for p in acc["per_pass"]] == [2, 1, 2]
    assert (acc["min"], acc["max"]) == (round(1 / 3, 4), round(2 / 3, 4))
    assert s["pass_hat_k"] == round(1 / 3, 4) and s["pass_at_k"] == round(2 / 3, 4)
    assert s["flaky"] == ["B (2/3)"] and s["always"] == ["A"] and s["never"] == ["C"]
    w = wilson(5, 9)
    assert w is not None and acc["ci95_wilson_pooled"] == w.as_dict()
    ci = acc["ci95_bootstrap"]
    assert 0.0 <= ci["low"] <= acc["mean"] <= ci["high"] <= 1.0
    assert model_stats(trials) == s  # same input, same numbers (fixed seed)
    p = s["citation_precision"]
    assert (p["hit"], p["total"]) == (8, 12)  # A 2/2 x3 + B 1/2, 0/2, 1/2
    assert (p["per_pass_min"], p["per_pass_max"]) == (0.5, 0.75)
    assert s["link_recall"] is None
    c = s["cost_usd"]
    assert c["total"] == 0.9 and c["per_pass_total_min"] == c["per_pass_total_max"] == 0.3
    assert s["latency_s"]["median"] == 10.0
    base = model_stats(trials, "baseline")
    assert base["accuracy"]["mean"] == 0.0 and "cost_usd" not in base


def test_uneven_repeats_and_file_order() -> None:
    part1 = {"label": "m", "cases": [_row("A", False), _row("B", True)]}
    part2 = {"label": "m", "cases": [_row("A", True, 2), _row("A", True, 1)]}
    trials = trials_by_case([part1, part2])["m"]
    assert [r["agent"]["pass"] for r in trials["A"]] == [False, True, True]
    s = model_stats(trials)
    assert (s["k_min"], s["k_max"]) == (1, 3)
    assert [p["complete"] for p in s["accuracy"]["per_pass"]] == [True, False, False]
    assert s["accuracy"]["min"] == s["accuracy"]["max"] == 0.5  # only pass 1 is complete
    assert s["flaky"] == ["A (2/3)"]
    assert trials_by_case([{"label": "skip", "cases": []}]) == {}


def test_report_on_common_ids_and_markdown() -> None:
    runs = [{"label": "m1", "cases": TOY}, {"label": "m2", "cases": [_row("A", True)]}]
    rep = repeat_report(runs, {"A"})
    assert set(rep) == {"m1", "m2"} and rep["m1"]["agent"]["cases"] == 1
    text = markdown(repeat_report(runs))
    assert "pass^k" in text and "B (2/3)" in text and "| m2 | 1 | 1 (1) |" in text


def test_stratified_sample_is_proportional_and_reproducible() -> None:
    cases = [Case(f"{p}-{i}", p, "q") for p, n in (("a", 15), ("b", 12), ("c", 8), ("d", 3))
             for i in range(n)]  # fmt: skip
    s1, s2 = stratified_sample(cases, 16, 1), stratified_sample(cases, 16, 1)
    assert s1 == s2 and len(s1) == 16
    assert Counter(c.project for c in s1) == {"a": 6, "b": 5, "c": 4, "d": 1}
    assert [c.id for c in s1] == [c.id for c in cases if c in s1]  # input order kept
    assert stratified_sample(cases, 16, 2) != s1
    assert stratified_sample(cases, 99, 1) == cases
    assert {c.project for c in stratified_sample(cases, 4, 3)} == {"a", "b", "c", "d"}


# ---- negative controls ---------------------------------------------------------------------


def test_negative_control_wrong_answer_scores_zero_across_repeats() -> None:
    rows = control_rows(WEEK3, WRONG_ANSWER, k=3)
    assert len(rows) == 3 * len(WEEK3) and survivors(rows) == []
    s = model_stats(trials_by_case([{"label": "wrong", "cases": rows}])["wrong"])
    assert s["accuracy"]["mean"] == 0.0 and s["accuracy"]["ci95_bootstrap"] == {
        "low": 0.0,
        "high": 0.0,
    }
    assert s["pass_hat_k"] == 0.0 and s["pass_at_k"] == 0.0 and s["flaky"] == []
    assert s["citation_precision"]["hit"] == 0 and s["citation_precision"]["total"] > 0
    assert s["link_recall"]["hit"] == 0


def test_negative_control_fake_citations_flip_every_must_cite_case() -> None:
    answers: dict[str, str] = {}
    for f in sorted(D27.glob("*.json")):
        for r in json.loads(f.read_text(encoding="utf-8"))["cases"]:
            if r["agent"]["pass"]:
                answers.setdefault(r["id"], r["answer"])
    by_id = {c.id: c for c in WEEK3}
    passing = [by_id[i] for i in answers]
    assert len(survivors(control_rows(passing, None, 1, answers=answers))) == len(passing)
    faked = {k: fake_citations(v) for k, v in answers.items()}
    rows = control_rows(passing, None, 2, answers=faked)
    must_cite = {c.id for c in passing if c.must_cite}
    assert len(must_cite) >= 30 and not must_cite & set(survivors(rows))
    precs = [r["agent"]["precision"] for r in rows if r["agent"]["precision"]]
    assert precs and sum(p["hit"] for p in precs) == 0
    # with the workflow's citation verdict (fake paths never match tool evidence) all fail
    assert survivors(control_rows(passing, None, 1, accepted=False, answers=faked)) == []


# ---- CLI -----------------------------------------------------------------------------------


@pytest.fixture
def cli_logging() -> Iterator[None]:
    """The CLI points structlog at CliRunner's stderr, which closes after the call: put the
    defaults back so later tests can still log."""
    yield
    structlog.reset_defaults()


@pytest.mark.usefixtures("cli_logging")
def test_eval_repeats_cli_reports_spread_and_skips(tmp_path: Path) -> None:
    from lma.cli import app

    a = tmp_path / "a.json"
    a.write_text(json.dumps({"model": "m1", "cases": TOY}))
    b = tmp_path / "b.json"
    b.write_text(json.dumps({"model": "m2", "cases": [_row("A", True), _row("B", False)]}))
    skip = tmp_path / "g.json"
    skip.write_text(json.dumps({"model": "gemini:gemini-4-neon", "skipped": "no key", "cases": []}))
    md, js = tmp_path / "r.md", tmp_path / "r.json"
    res = CliRunner().invoke(
        app, ["eval-repeats", str(a), str(b), str(skip), "--out", str(md), "--json", str(js)]
    )
    assert res.exit_code == 0, res.output
    text = md.read_text()
    assert "Like for like: the 2 cases every model ran" in text
    assert "gemini:gemini-4-neon: skipped (no key)" in text
    data = json.loads(js.read_text())
    assert data["common"]["case_ids"] == ["A", "B"]
    assert data["all"]["m1"]["agent"]["flaky"] == ["B (2/3)"]
    only_a = tmp_path / "only_a.json"
    only_a.write_text(json.dumps({"model": "x", "cases": [_row("A", True)]}))
    res = CliRunner().invoke(
        app, ["eval-repeats", str(a), "--same-cases", str(only_a), "--json", str(js)]
    )
    assert res.exit_code == 0, res.output
    assert json.loads(js.read_text())["all"]["m1"]["agent"]["cases"] == 1


@pytest.mark.usefixtures("cli_logging")
def test_eval_skips_gemini_without_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No Gemini key: `lma eval` records a skip and exits 0 before any graph or model call."""
    import lma.cli as cli
    from lma.gateway import routes

    monkeypatch.setattr(routes, "lookup_secret", lambda name: None)
    monkeypatch.setattr(cli, "RUNS_DIR", tmp_path)
    out = tmp_path / "gemini.json"
    res = CliRunner().invoke(cli.app, [
        "eval", "--cases", str(ROOT / "lma" / "evals" / "dev" / "golden.yaml"),
        "--only", "demo-secret",
        "--worker", "generic", "--model", "gemini", "--checkpointer", "memory",
        "--repeats", "2", "--out", str(out),
    ])  # fmt: skip
    assert res.exit_code == 0, res.output
    data = json.loads(out.read_text())
    assert data["cases"] == [] and "GEMINI_API_KEY" in data["skipped"]
    assert "GOOGLE_API_KEY" in data["skipped"]
