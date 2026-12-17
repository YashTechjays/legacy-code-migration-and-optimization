"""Path checks: did the agent take a sensible route to its answer? Code only, no model.

The answer checks (lma/evals/golden.py) say whether the answer is right. These checks read
the tool calls `lma eval` saved with every trial (`tools`, `evidence_paths`, `loops_blocked`
on the row) and say whether the route was right. They never change pass/fail of an answer;
they are a second measure, reported beside it.

| rule                 | question it answers      | passes when                                    |
|----------------------|--------------------------|------------------------------------------------|
| allowed              | the right tools?         | no call to a tool outside the worker's list    |
| reached_source       | the right tools?         | every file the ground truth says must be cited |
|                      |                          | was returned by a tool (cases with `must_cite`)|
| searched_before_none | the right tools?         | a case whose truth is "nothing / unknown" got  |
|                      |                          | at least one retrieval call before the answer  |
| expected_tools       | the right tools?         | every tool the case names in `expect_tools` was|
|                      |                          | called (cases that name any)                   |
| skill_first          | a sensible order?        | a how-to guide (`load_skill`), when used, is   |
|                      |                          | loaded before the first retrieval call of that |
|                      |                          | attempt                                        |
| no_repeat            | no repeated steps?       | no identical call (tool + arguments) twice in  |
|                      |                          | one attempt, and the loop guard blocked nothing|
| no_redo_on_retry     | no repeated steps?       | the retry after a rejected citation check makes|
|                      |                          | no call the first attempt already made (trials |
|                      |                          | with a retry)                                  |
| no_error             | no wasted steps?         | no call was rejected or failed                 |
| within_budget        | no wasted steps?         | at most STEP_BUDGET tool calls                 |

A trial passes the path check when every rule that applies to it passes. Calls that came
back empty are counted and reported, but are not a failure: for a "nothing found" case an
empty search is the correct outcome.

An answer can take two attempts: when the citation check rejects the first, the answerer
runs once more (`steps` on the row has one entry per attempt, with its number of tool
calls). Until 18 Dec 2026 `no_repeat` and `skill_first` looked at both attempts as one list,
so a retry that searched again counted as "the agent repeats itself". Split by attempt, the
agent repeats a call inside one attempt in 3 of 1,634 saved trials; the repeats are the
retry. `no_redo_on_retry` now holds that case, and the other two rules read one attempt at
a time. A trial that failed the old `no_repeat` fails one of the two new rules, so the
change moves failures to the right name and does not remove them.

The thresholds were fixed from the harness configuration before any result was scored:
STEP_BUDGET is the worker's turn limit (LMA_MAX_AGENT_TURNS, default 12).

`expect_tools` is written per case from the ground truth: the tool without which the facts
cannot be reached (a statement detail the graph does not hold needs `read_cited_source`; a
list over a whole repo or a "nothing exists" answer needs `search_code`). Only the fourth
held-out set has it, and it was written on 17 Dec 2026 after that set's runs, by someone who
had seen which tools the agent used.

Known limits: a row holds the number of evidence spans per call, not their paths, so
"read a file only after a search returned it" cannot be checked; `reached_source` counts
the evidence of the deterministic briefing nodes as well as the worker's own calls.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from lma.evals.golden import Case

STEP_BUDGET = 12  # = LMA_MAX_AGENT_TURNS default (lma/config.py)
RULES = (
    "allowed", "reached_source", "searched_before_none", "expected_tools", "skill_first",
    "no_repeat", "no_redo_on_retry", "no_error", "within_budget",
)  # fmt: skip
GUIDE = "load_skill"
RETRIEVAL = (
    "search_code", "get_neighbourhood", "find_db_usage", "find_cross_repo_links",
    "analyze_report", "read_cited_source",
)  # fmt: skip
DENIED = "denied"
LOOP_PREFIX = "loop:"


def has_path_data(row: dict[str, Any]) -> bool:
    """Rows saved before 14 Dec 2026 carry no tool list and cannot be path-checked."""
    return isinstance(row.get("tools"), list) and "evidence_paths" in row


def _covered(path: str, evidence_paths: Sequence[str]) -> bool:
    return any(e == path or e.startswith(path) for e in evidence_paths)


def _key(call: dict[str, Any]) -> str:
    return str(call.get("tool") or "") + "|" + json.dumps(
        call.get("args"), sort_keys=True, default=str)  # fmt: skip


def attempts(row: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """The saved tool calls, one list per answerer attempt (`steps` holds the number of
    calls of each). One list when the row has no usable `steps`."""
    calls: list[dict[str, Any]] = list(row.get("tools") or [])
    sizes = [int(s.get("tool_calls") or 0) for s in row.get("steps") or []
             if s.get("node") == "answerer"]  # fmt: skip
    if len(sizes) < 2 or sum(sizes) != len(calls):
        return [calls]
    out, at = [], 0
    for n in sizes:
        out.append(calls[at : at + n])
        at += n
    return out


def _guide_first(calls: Sequence[dict[str, Any]]) -> bool | None:
    names = [str(c.get("tool") or "") for c in calls]
    guide_at = [i for i, n in enumerate(names) if n == GUIDE]
    retrieval_at = [i for i, n in enumerate(names) if n in RETRIEVAL]
    if not guide_at:
        return None
    return not retrieval_at or max(guide_at) < retrieval_at[0]


def path_checks(case: Case, row: dict[str, Any]) -> dict[str, bool | None]:
    """Rule -> passed, or None when the rule does not apply to this trial."""
    calls: list[dict[str, Any]] = list(row.get("tools") or [])
    names = [str(c.get("tool") or "") for c in calls]
    errors = [str(c.get("error") or "") for c in calls]
    evidence_paths: list[str] = list(row.get("evidence_paths") or [])
    retrieval_at = [i for i, n in enumerate(names) if n in RETRIEVAL]
    tries = attempts(row)
    try_keys = [[_key(c) for c in t] for t in tries]
    guide = [g for g in (_guide_first(t) for t in tries) if g is not None]
    first_keys = set(try_keys[0])
    nothing_case = case.expect_unknown or "negative" in case.tags
    return {
        "allowed": DENIED not in errors,
        "reached_source": all(_covered(p, evidence_paths) for p in case.must_cite)
        if case.must_cite else None,
        "searched_before_none": bool(retrieval_at) if nothing_case else None,
        "expected_tools": all(t in names for t in case.expect_tools)
        if case.expect_tools else None,
        "skill_first": all(guide) if guide else None,
        "no_repeat": all(len(k) == len(set(k)) for k in try_keys)
        and not int(row.get("loops_blocked") or 0),
        "no_redo_on_retry": not any(k in first_keys for later in try_keys[1:] for k in later)
        if len(tries) > 1 else None,
        "no_error": not any(e and e != DENIED and not e.startswith(LOOP_PREFIX)
                            for e in errors),
        "within_budget": len(calls) <= STEP_BUDGET,
    }  # fmt: skip


def path_pass(checks: dict[str, bool | None]) -> bool:
    return all(v for v in checks.values() if v is not None)


def empty_calls(row: dict[str, Any]) -> int:
    """Retrieval calls that returned no evidence (reported, not a failure)."""
    calls = [c for c in row.get("tools") or [] if c.get("tool") in RETRIEVAL]
    return sum(1 for c in calls if not c.get("evidence") and not c.get("error"))


def path_report(runs: Sequence[dict[str, Any]], cases: dict[str, Case]) -> list[dict[str, Any]]:
    """Per run (`{"label", "cases"}`; `agent_pass` on the rows is taken as given): how many
    trials pass each rule and all of them, tool calls per trial, empty calls, and the
    cross-table of path pass against answer pass."""
    out = []
    for run in runs:
        rows = [r for r in run["cases"] if r["id"] in cases and has_path_data(r)]
        rules = {name: {"passed": 0, "applies": 0} for name in RULES}
        cross = {"path_ok_answer_ok": 0, "path_ok_answer_bad": 0,
                 "path_bad_answer_ok": 0, "path_bad_answer_bad": 0}  # fmt: skip
        failed: list[dict[str, Any]] = []
        n_calls = n_empty = 0
        for r in rows:
            checks = path_checks(cases[r["id"]], r)
            for name, v in checks.items():
                if v is not None:
                    rules[name]["applies"] += 1
                    rules[name]["passed"] += int(v)
            ok, answer_ok = path_pass(checks), bool(r.get("agent_pass"))
            cross[f"path_{'ok' if ok else 'bad'}_answer_{'ok' if answer_ok else 'bad'}"] += 1
            n_calls += len(r.get("tools") or [])
            n_empty += empty_calls(r)
            if not ok:
                failed.append({"id": r["id"], "repeat": r.get("repeat", 1),
                               "answer_pass": answer_ok, "tool_calls": len(r.get("tools") or []),
                               "broken": [k for k, v in checks.items() if v is False]})  # fmt: skip
        out.append({
            "label": run["label"], "trials": len(rows),
            "no_path_data": sum(1 for r in run["cases"] if not has_path_data(r)),
            "path_pass": len(rows) - len(failed), "rules": rules, "cross": cross,
            "tool_calls": n_calls, "empty_calls": n_empty, "failed": failed,
        })  # fmt: skip
    return out


def _share(k: int, n: int) -> str:
    return f"{k}/{n} ({round(100 * k / n)}%)" if n else "-"


def markdown(report: Sequence[dict[str, Any]]) -> str:
    head = ["Run", "Trials", "Path pass", *RULES, "Calls per trial", "Empty calls"]
    lines = ["### Path checks (rules in lma/evals/paths.py)", "",
             "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]  # fmt: skip
    for r in report:
        n = r["trials"]
        cells = [r["label"], str(n), _share(r["path_pass"], n)]
        cells += [_share(r["rules"][k]["passed"], r["rules"][k]["applies"]) for k in RULES]
        cells += [f"{r['tool_calls'] / n:.1f}" if n else "-",
                  _share(r["empty_calls"], r["tool_calls"])]  # fmt: skip
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "### Path against answer (trials)", "",
              "| Run | Path ok, answer ok | Path ok, answer wrong | Path broken, answer ok "
              "| Path broken, answer wrong | Answers right when path ok "
              "| Answers right when path broken |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in report:
        c = r["cross"]
        ok_n = c["path_ok_answer_ok"] + c["path_ok_answer_bad"]
        bad_n = c["path_bad_answer_ok"] + c["path_bad_answer_bad"]
        lines.append(
            f"| {r['label']} | {c['path_ok_answer_ok']} | {c['path_ok_answer_bad']} "
            f"| {c['path_bad_answer_ok']} | {c['path_bad_answer_bad']} "
            f"| {_share(c['path_ok_answer_ok'], ok_n)} | {_share(c['path_bad_answer_ok'], bad_n)} |"
        )
    skipped = [(r["label"], r["no_path_data"]) for r in report if r["no_path_data"]]
    if skipped:
        lines += ["", "Rows without saved tool calls (not checked): "
                  + ", ".join(f"{label} {n}" for label, n in skipped) + "."]  # fmt: skip
    return "\n".join(lines) + "\n"


def failed_markdown(report: Sequence[dict[str, Any]], limit: int = 40) -> str:
    lines = ["### Trials with a broken path", "",
             "| Run | Case | Trial | Broken rules | Tool calls | Answer |",
             "|---|---|---|---|---|---|"]  # fmt: skip
    rows = [(r["label"], f) for r in report for f in r["failed"]]
    for label, f in rows[:limit]:
        answer = "pass" if f["answer_pass"] else "fail"
        lines.append(f"| {label} | {f['id']} | {f['repeat']} | {', '.join(f['broken'])} "
                     f"| {f['tool_calls']} | {answer} |")  # fmt: skip
    if len(rows) > limit:
        lines.append(f"\n{len(rows) - limit} more in the JSON.")
    return "\n".join(lines) + "\n"
