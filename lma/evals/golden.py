"""Golden-set eval: code-based pass/fail checks on an answer (no LLM judge).

A case passes when every check passes:
- `must_include`: each regex (case-insensitive) appears in the answer: the facts.
- `must_cite`: each `repo/path` appears in at least one citation in the answer.
- `must_not_include`: no regex appears (a leaked secret, a made-up definite target).
- `expect_unknown`: the answer says the thing can't be determined statically.
- For the agent, the workflow's citation check must also have accepted the answer
  (every citation overlaps tool evidence, and no claim line is uncited).

The same checks run on a no-agent baseline: the deterministic briefing the graph nodes
produce before any model or tool call. If the baseline passed too, the eval would not
show that the agent matters.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from lma.agents.citations import CITE

UNKNOWN = re.compile(
    r"\bunknown\b|not statically|can(?:not|['\u2019]t) be (?:determined|resolved)|"
    r"no (?:code|function|evidence)\b.{0,40}\b(?:found|exists?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Case:
    id: str
    project: str
    question: str
    must_include: tuple[str, ...] = ()
    must_cite: tuple[str, ...] = ()
    must_not_include: tuple[str, ...] = ()
    expect_unknown: bool = False
    tags: tuple[str, ...] = ()


@dataclass
class CaseScore:
    case_id: str
    passed: bool
    failures: list[str] = field(default_factory=list)


def load_cases(path: Path) -> list[Case]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = []
    for raw in data["cases"]:
        cases.append(Case(
            id=str(raw["id"]), project=str(raw["project"]), question=str(raw["question"]),
            must_include=tuple(raw.get("must_include", ())),
            must_cite=tuple(raw.get("must_cite", ())),
            must_not_include=tuple(raw.get("must_not_include", ())),
            expect_unknown=bool(raw.get("expect_unknown", False)),
            tags=tuple(raw.get("tags", ())),
        ))  # fmt: skip
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case ids in golden set")
    return cases


def cited_paths(text: str) -> set[str]:
    return {f"{m.group(1)}/{m.group(2)}" for m in CITE.finditer(text)}


def score(case: Case, text: str, accepted: bool | None = None) -> CaseScore:
    """`accepted` is the workflow's citation verdict (None for the baseline)."""
    fails: list[str] = []
    for rx in case.must_include:
        if not re.search(rx, text, re.IGNORECASE):
            fails.append(f"missing fact /{rx}/")
    paths = cited_paths(text)
    for p in case.must_cite:
        if not any(c == p or c.startswith(p) for c in paths):
            fails.append(f"no citation of {p}")
    for rx in case.must_not_include:
        if re.search(rx, text, re.IGNORECASE):
            fails.append(f"forbidden /{rx}/")
    if case.expect_unknown and not UNKNOWN.search(text):
        fails.append("does not say it is unknown / not statically determinable")
    if accepted is False:
        fails.append("citation check rejected the answer")
    return CaseScore(case.id, not fails, fails)


def summarise(scores: list[CaseScore]) -> dict[str, Any]:
    passed = sum(s.passed for s in scores)
    return {"passed": passed, "total": len(scores),
            "rate": round(passed / len(scores), 3) if scores else 0.0}  # fmt: skip
