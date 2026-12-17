"""Golden-set eval: code-based pass/fail checks on an answer (no LLM judge).

A case passes when every check passes:
- `must_include`: each regex (case-insensitive) appears in the answer: the facts.
- `must_cite`: each `repo/path` appears in at least one citation in the answer.
- `must_not_include`: no regex appears (a leaked secret, a made-up definite target).
- `expect_unknown`: the answer says the thing can't be determined statically.
- For the agent, the workflow's citation check must also have accepted the answer
  (every citation overlaps tool evidence, and no claim line is uncited).

Two measures sit beside pass/fail (Week 3); they never change it:
- citation precision: of the distinct `repo/path`s an answer cites, the share that the
  ground truth lists as relevant (`must_cite` + `may_cite`, prefix match). Only for cases
  that list relevant paths.
- cross-repo link recall: of the case's expected `links`, the share the answer states.
  A link is a list of regexes that must all match within LINK_WINDOW consecutive lines
  (both ends named together, e.g. the caller and the endpoint it posts to).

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
    may_cite: tuple[str, ...] = ()  # also correct to cite (citation precision only)
    links: tuple[tuple[str, ...], ...] = ()  # expected cross-repo links (link recall only)
    truth: str = ""  # reference answer from the source, for a person and the LLM judge
    expect_tools: tuple[str, ...] = ()  # tools the route must call (path checks only)


@dataclass
class CaseScore:
    case_id: str
    passed: bool
    failures: list[str] = field(default_factory=list)


LINK_WINDOW = 3  # lines: both ends of a link must be stated this close together


def load_cases(path: Path) -> list[Case]:
    """Cases of a YAML file; `include: [other.yaml]` (relative paths) loads those first."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = []
    for inc in data.get("include", ()):
        cases += load_cases(path.parent / str(inc))
    for raw in data.get("cases", ()):
        links = tuple(tuple(str(rx) for rx in link) for link in raw.get("links", ()))
        if any(len(link) < 2 for link in links):
            raise ValueError(f"case {raw['id']}: a link needs at least two ends")
        cases.append(Case(
            id=str(raw["id"]), project=str(raw["project"]), question=str(raw["question"]),
            must_include=tuple(raw.get("must_include", ())),
            must_cite=tuple(raw.get("must_cite", ())),
            must_not_include=tuple(raw.get("must_not_include", ())),
            expect_unknown=bool(raw.get("expect_unknown", False)),
            tags=tuple(raw.get("tags", ())),
            may_cite=tuple(raw.get("may_cite", ())),
            links=links,
            truth=" ".join(str(raw.get("truth", "")).split()),
            expect_tools=tuple(str(t) for t in raw.get("expect_tools", ())),
        ))  # fmt: skip
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case ids in golden set")
    return cases


def cited_paths(text: str) -> set[str]:
    return {f"{m.group(1)}/{m.group(2)}" for m in CITE.finditer(text)}


def _covers(prefixes: tuple[str, ...], path: str) -> bool:
    return any(path == p or path.startswith(p) for p in prefixes)


@dataclass(frozen=True)
class Ratio:
    hit: int
    total: int

    @property
    def rate(self) -> float | None:
        return round(self.hit / self.total, 3) if self.total else None


def citation_precision(case: Case, text: str) -> tuple[Ratio, list[str]] | None:
    """Correct distinct cited paths / distinct cited paths, plus the off-list paths (so a
    reader can judge them). None when the case lists no relevant paths."""
    relevant = case.must_cite + case.may_cite
    if not relevant:
        return None
    paths = sorted(cited_paths(text))
    off = [p for p in paths if not _covers(relevant, p)]
    return Ratio(len(paths) - len(off), len(paths)), off


def link_found(link: tuple[str, ...], text: str, window: int = LINK_WINDOW) -> bool:
    """All ends of the link match inside some run of `window` consecutive lines."""
    lines = text.splitlines() or [""]
    for i in range(max(1, len(lines) - window + 1)):
        chunk = "\n".join(lines[i : i + window])
        if all(re.search(rx, chunk, re.IGNORECASE) for rx in link):
            return True
    return False


def link_recall(case: Case, text: str) -> tuple[Ratio, list[int]] | None:
    """Expected links stated / expected links, plus the indexes of the missed ones.
    None when the case expects no links."""
    if not case.links:
        return None
    missed = [i for i, link in enumerate(case.links) if not link_found(link, text)]
    return Ratio(len(case.links) - len(missed), len(case.links)), missed


def pretty(rx: str) -> str:
    """A regex as words, for display: `nothing (?:was )?(?:run|changed)` -> nothing was run or
    changed. Display only; matching always uses the regex."""
    t = re.sub(r"\\[bB]|\(\?[:i]|[()^$]", "", rx)
    t = re.sub(r"\\s[+*]?|\\W[+*]?", " ", t)
    t = re.sub(r"\.(?:[*+]|\{\d*,?\d*\})\??", " … ", t)
    t = re.sub(r"\[([^\]]*)\][*+?]?", lambda m: m.group(1)[:1], t)
    t = t.replace("\\", "").replace("?", "").replace("|", " or ")
    return re.sub(r"\s+", " ", t).strip()


@dataclass(frozen=True)
class Check:
    label: str  # what was checked, for display
    passed: bool
    failure: str  # the message when it fails


def checks(case: Case, text: str, accepted: bool | None = None) -> list[Check]:
    """Every check of a case, passed or not (`score` keeps only the failures)."""
    out: list[Check] = []
    for rx in case.must_include:
        out.append(Check(f"mentions {pretty(rx)}", bool(re.search(rx, text, re.IGNORECASE)),
                         f"missing fact /{rx}/"))  # fmt: skip
    paths = cited_paths(text)
    for p in case.must_cite:
        hit = any(c == p or c.startswith(p) for c in paths)
        out.append(Check(f"cites {p}", hit, f"no citation of {p}"))
    for i, rx in enumerate(case.must_not_include, start=1):
        # the label hides the pattern: it may be a (fake) secret that must not reach a screen
        out.append(Check(f"never says forbidden text #{i}", not re.search(rx, text, re.IGNORECASE),
                         f"forbidden /{rx}/"))  # fmt: skip
    if case.expect_unknown:
        out.append(Check("says unknown (no guess)", bool(UNKNOWN.search(text)),
                         "does not say it is unknown / not statically determinable"))  # fmt: skip
    if accepted is not None:
        out.append(Check("citation check accepted", accepted,
                         "citation check rejected the answer"))  # fmt: skip
    return out


def score(case: Case, text: str, accepted: bool | None = None) -> CaseScore:
    """`accepted` is the workflow's citation verdict (None for the baseline)."""
    fails = [c.failure for c in checks(case, text, accepted) if not c.passed]
    return CaseScore(case.id, not fails, fails)


def summarise(scores: list[CaseScore]) -> dict[str, Any]:
    passed = sum(s.passed for s in scores)
    return {"passed": passed, "total": len(scores),
            "rate": round(passed / len(scores), 3) if scores else 0.0}  # fmt: skip
