"""Path checks (lma/evals/paths.py) and the weakened-agent switch (`--without-tool`). Offline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from lma.agents.workers import make_worker
from lma.config import get_settings
from lma.evals.golden import Case, load_cases
from lma.evals.paths import (
    RULES,
    STEP_BUDGET,
    empty_calls,
    has_path_data,
    markdown,
    path_checks,
    path_pass,
    path_report,
)
from lma.mcp_server.launch import stdio_launch
from lma.mcp_server.server import DEMO_TOOLS

ROOT = Path(__file__).resolve().parents[2]
CASE = Case(id="c1", project="demo", question="q", must_cite=("billing-api/src/orders.php",))
NOTHING = Case(id="c2", project="demo", question="q", tags=("negative",))


def call(tool: str, error: str | None = None, evidence: int = 1, **args: Any) -> dict[str, Any]:
    return {"tool": tool, "args": args, "error": error, "evidence": evidence}


def row(tools: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {"id": "c1", "tools": tools, "loops_blocked": 0, "agent_pass": True,
            "evidence_paths": ["billing-api/src/orders.php"], **extra}  # fmt: skip


def test_a_clean_route_passes_every_rule_that_applies() -> None:
    r = row([call("load_skill", evidence=0, name="trace"), call("search_code", query="orders"),
             call("read_cited_source", repo="billing-api", path="src/orders.php")])  # fmt: skip
    checks = path_checks(CASE, r)
    assert set(checks) == set(RULES)
    assert checks["searched_before_none"] is None  # not a "nothing found" case
    assert path_pass(checks)


@pytest.mark.parametrize(
    ("rule", "bad"),
    [
        ("allowed", row([call("Bash", error="denied", command="ls")])),
        ("reached_source", row([call("search_code", query="x")], evidence_paths=["a/b.php"])),
        ("skill_first", row([call("search_code", query="x"), call("load_skill", name="t")])),
        ("no_repeat", row([call("search_code", query="x"), call("search_code", query="x")])),
        ("no_repeat", row([call("search_code", query="x")], loops_blocked=1)),
        ("no_error", row([call("search_code", error="tool failed", query="x")])),
        ("within_budget",
         row([call("search_code", query=str(i)) for i in range(STEP_BUDGET + 1)])),
    ],
)  # fmt: skip
def test_each_rule_fails_on_the_route_it_is_for(rule: str, bad: dict[str, Any]) -> None:
    checks = path_checks(CASE, bad)
    assert checks[rule] is False
    assert not path_pass(checks)


def test_expected_tools_rule_applies_only_to_cases_that_name_tools() -> None:
    wants = Case(id="c1", project="demo", question="q", expect_tools=("read_cited_source",))
    searched = row([call("search_code", query="a")])
    assert path_checks(CASE, searched)["expected_tools"] is None
    assert path_checks(wants, searched)["expected_tools"] is False
    read = row([call("search_code", query="a"), call("read_cited_source", path="p")])
    assert path_checks(wants, read)["expected_tools"] is True
    fourth = load_cases(ROOT / "lma/evals/heldout/heldout4.yaml")
    assert all(c.expect_tools and set(c.expect_tools) <= set(DEMO_TOOLS) for c in fourth)


def test_repeats_are_scored_per_attempt_and_a_retry_that_searches_again_has_its_own_rule() -> None:
    first = [call("load_skill", name="g"), call("search_code", query="a")]
    steps = [{"node": "answerer", "tool_calls": 2}, {"node": "answerer", "tool_calls": 2}]
    redo = path_checks(CASE, row([*first, *first], steps=steps))
    assert redo["no_repeat"] is True  # no call twice inside one attempt
    assert redo["skill_first"] is True  # the guide is first in each attempt
    assert redo["no_redo_on_retry"] is False
    fresh = [call("read_cited_source", path="p"), call("search_code", query="b")]
    assert path_checks(CASE, row([*first, *fresh], steps=steps))["no_redo_on_retry"] is True
    one = path_checks(CASE, row(first, steps=steps[:1]))
    assert one["no_redo_on_retry"] is None  # no retry, the rule does not apply
    # a row without usable steps is read as one attempt: the old behaviour
    assert path_checks(CASE, row([*first, *first]))["no_repeat"] is False


def test_a_nothing_found_case_needs_a_retrieval_call() -> None:
    assert path_checks(NOTHING, row([]))["searched_before_none"] is False
    only_guide = row([call("load_skill", name="t")])
    assert path_checks(NOTHING, only_guide)["searched_before_none"] is False
    empty = row([call("search_code", evidence=0, query="pdf")])
    assert path_checks(NOTHING, empty)["searched_before_none"] is True
    assert empty_calls(empty) == 1  # counted, not failed: an empty search is right here
    assert path_pass(path_checks(NOTHING, empty))


def test_report_counts_and_cross_table() -> None:
    good = row([call("search_code", query="x")])
    bad = row([call("search_code", query="x"), call("search_code", query="x")], agent_pass=False)
    old = {"id": "c1", "agent_pass": True}  # a row from before tool calls were saved
    rep = path_report([{"label": "m", "cases": [good, bad, old]}], {"c1": CASE})[0]
    assert (rep["trials"], rep["path_pass"], rep["no_path_data"]) == (2, 1, 1)
    assert rep["rules"]["no_repeat"] == {"passed": 1, "applies": 2}
    assert rep["cross"]["path_ok_answer_ok"] == 1
    assert rep["cross"]["path_bad_answer_bad"] == 1
    assert rep["failed"][0]["broken"] == ["no_repeat"]
    assert not has_path_data(old)
    assert "1/2 (50%)" in markdown([rep])


def test_committed_results_can_be_path_checked() -> None:
    cases = {c.id: c for c in load_cases(ROOT / "lma" / "evals" / "heldout" / "heldout4.yaml")}
    f = ROOT / "docs" / "evidence" / "evals" / "week3-heldout4" / "after-haiku-5-5-3x16.json"
    rep = path_report([{"label": "x", "cases": json.loads(f.read_text())["cases"]}], cases)[0]
    assert rep["trials"] == 48
    assert rep["no_path_data"] == 0
    assert rep["rules"]["allowed"]["passed"] == 48  # the worker never left its tool list


def test_without_tool_hides_the_tool_from_the_worker_and_the_server() -> None:
    gone = ("search_code", "read_cited_source")
    w = make_worker("claude_sdk", get_settings(), model="claude-haiku-5-5", without_tools=gone)
    assert [t for t in DEMO_TOOLS if t not in gone] == list(w.tools)  # type: ignore[attr-defined]
    assert not any(a.endswith(gone) for a in w.allowed)  # type: ignore[attr-defined]
    launch = stdio_launch("demo", demo_tools=True, without=gone)
    assert launch.args[-4:] == ["--without", "search_code", "--without", "read_cited_source"]
    with pytest.raises(ValueError, match="unknown tools"):
        make_worker("claude_sdk", get_settings(), without_tools=("no_such_tool",))


def test_judge_rubric_file_is_the_judge_prompt_and_is_pinned_per_version() -> None:
    import hashlib

    from lma.evals import judge

    text = judge.RUBRIC_FILE.read_text(encoding="utf-8").rstrip("\n")
    assert text == judge.SYSTEM
    pinned = {"judge-v2": "31156cccd3d0d441c80642d63d9e258119dcbf69651c269c79a9b9cf3d234fd3"}
    # editing the rubric without a new JUDGE_VERSION breaks the comparison with saved verdicts
    assert hashlib.sha256(text.encode()).hexdigest() == pinned[judge.JUDGE_VERSION]
