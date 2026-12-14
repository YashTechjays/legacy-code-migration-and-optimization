"""Citation enforcement: every citation in an answer must match evidence the tools returned."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

# The path may hold spaces (`Connected Services/...` in .NET projects) but no line break.
# Until 14 Dec 2026 it could not, so a valid citation of such a file was not seen and its
# line was rejected as uncited (found on the eval set, D33).
CITE = re.compile(r"\[([A-Za-z0-9._-]+)/([^\]\n:]+):L(\d+)(?:-L(\d+))?\]")
_CLAIM_LINE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+\S|^\s*[A-Za-z(`]")
# A line that only reports a search finding nothing can't carry a citation, so it is
# treated like an "unknown" line. Narrow on purpose: "there is no index on X" is a claim
# and still needs a cite. (Found by the golden set: case demo-refunds.)
_NOT_FOUND = re.compile(
    r"\b(?:could(?:n't|n\u2019t| not) find|not found|found no(?:thing)?|"
    r"no (?:\w+ ){0,5}(?:was|were) found)\b",
    re.IGNORECASE,
)

# Label of a caveat that is kept without a citation (see drop_uncited).
UNVERIFIED = "Not verified (no citation): "
_BULLET = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+")
# Words that limit or doubt a statement. A line with one of them is a caveat, not a finding.
_CAVEAT = re.compile(
    r"\b(?:possibl[ey]|not proven|unproven|may|might|could|unclear|uncertain|unconfirmed|"
    r"not (?:confirmed|verified|established|shown|resolved|traced|checked)|"
    r"only (?:holds|when|if|applies)|depends on|assum\w+|likely|probably|appears to|seems|"
    r"low confidence|inferred|caveat|however|unless|except (?:when|if|for)|"
    r"(?:can|could|would) not be|at run ?time|dynamic(?:ally)?)\b",
    re.IGNORECASE,
)

# A line in which the agent reports on its own search ("I did not confirm ...", "the graph
# does not show ...") states what is missing, not a fact about the code, so there is nothing
# to cite. Narrow on purpose: it needs the agent or the graph as the subject plus a negative.
# Limit: a positive claim added to the same line rides along unchecked. (Designed on the
# saved dev-set answers, then measured on the held-out set, D33.)
_SELF_REPORT = re.compile(
    r"\b(?:I|we)(?: also| still)? (?:did(?:n['\u2019]t| not)|could(?:n['\u2019]t| not)|"
    r"can(?:['\u2019]t|not| not)|am not|dropped|left out)\b|\bI['\u2019]m not\b|"
    r"\bthe (?:graph|search|tools?|tool results?)(?: also| still)? "
    r"(?:does(?:n['\u2019]t| not)|do(?:n['\u2019]t| not)|did(?:n['\u2019]t| not)|"
    r"shows? (?:no|only)|has no|records? no|lists? (?:no|only)|returned no)\b",
    re.IGNORECASE,
)


@dataclass
class CitationReport:
    total: int = 0
    valid: int = 0
    invalid: list[str] = field(default_factory=list)
    uncited_claims: list[str] = field(default_factory=list)
    # no citation, no claim line, and at least one line that says "unknown" or "not found":
    # an honest "I searched and found nothing" answer (D34)
    nothing_found: bool = False

    @property
    def precision(self) -> float:
        return self.valid / self.total if self.total else 0.0

    @property
    def ok(self) -> bool:
        return self.total > 0 and not self.invalid


def check_citations(answer: str, seen: list[dict[str, Any]]) -> CitationReport:
    spans: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for ev in seen:
        key = (str(ev["repo"]), str(ev["path"]))
        spans.setdefault(key, []).append((int(ev["line_start"]), int(ev["line_end"])))
    report = CitationReport()
    for m in CITE.finditer(answer):
        repo, path, a, b = m.group(1), m.group(2), int(m.group(3)), int(m.group(4) or m.group(3))
        report.total += 1
        ok = any(s <= b and a <= e for s, e in spans.get((repo, path), []))
        if ok:
            report.valid += 1
        else:
            report.invalid.append(m.group(0))
    for line in answer.splitlines():
        if is_uncited_claim(line):
            report.uncited_claims.append(line.strip()[:120])
    report.nothing_found = (
        report.total == 0
        and not report.uncited_claims
        and any("unknown" in ln.lower() or _NOT_FOUND.search(ln) for ln in answer.splitlines())
    )
    return report


def _is_heading(text: str) -> bool:
    """`Writers:` and `**Writers:**` introduce what follows; they state nothing themselves."""
    return text.startswith("#") or text.rstrip("*_` ").endswith(":")


def is_uncited_claim(line: str) -> bool:
    """A line that states something about the code and carries no citation."""
    text = line.strip()
    return bool(
        len(text) >= 50
        and _CLAIM_LINE.match(line)
        and not _is_heading(text)
        and UNVERIFIED not in text
        and not CITE.search(text)
        and "unknown" not in text.lower()
        and not _NOT_FOUND.search(text)
        and not _SELF_REPORT.search(text)
    )


def drop_uncited(answer: str) -> tuple[str, list[str], list[str]]:
    """After the one retry: the answer without its uncited claim lines, the lines that were
    removed, and the lines that were kept with a label.

    A plain claim without a citation is removed (D33). A caveat is kept: a line that limits
    or doubts what the answer says ("possible, not proven", "only when the flag is on")
    makes the reader more careful, and removing it would leave a more confident answer than
    the agent wrote. It stays, marked `Not verified (no citation):` so nobody reads it as a
    checked fact (D34). Limit: a wrong claim worded as a doubt is shown with that label.
    """
    kept: list[str] = []
    dropped: list[str] = []
    labelled: list[str] = []
    for line in answer.splitlines():
        if not is_uncited_claim(line):
            kept.append(line)
        elif _CAVEAT.search(line):
            m = _BULLET.match(line)
            head, body = (m.group(0), line[m.end() :]) if m else ("", line.lstrip())
            kept.append(f"{head}{UNVERIFIED}{body}")
            labelled.append(line.strip())
        else:
            dropped.append(line.strip())
    return "\n".join(kept).strip(), dropped, labelled


def iter_evidence(obj: Any) -> Iterator[dict[str, Any]]:
    """Every {repo, path, line_start, line_end} span anywhere in a tool result."""
    if isinstance(obj, dict):
        if {"repo", "path", "line_start"} <= obj.keys() and obj.get("line_start") is not None:
            yield {
                "repo": obj["repo"],
                "path": obj["path"],
                "line_start": obj["line_start"],
                "line_end": obj.get("line_end") or obj["line_start"],
            }
        if {"repo", "path", "line"} <= obj.keys() and isinstance(obj.get("line"), int):
            yield {"repo": obj["repo"], "path": obj["path"],
                   "line_start": obj["line"], "line_end": obj["line"]}  # fmt: skip
        for v in obj.values():
            yield from iter_evidence(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from iter_evidence(v)


def judge(report: CitationReport, searched: bool = False) -> tuple[bool, str]:
    """Accept only answers with citations, none invalid, no uncited claim lines.

    One exception (D34): an answer with no citation and no claim, which says that nothing
    was found, is accepted when the worker did search (`searched`: at least one tool call).
    "Nothing found" has nothing to cite; without a search it is a refusal, not a finding.
    """
    problems = []
    if report.total == 0 and not (report.nothing_found and searched):
        problems.append("the answer has no citations")
    if report.invalid:
        problems.append(f"citations not backed by any tool result: {report.invalid[:5]}")
    if report.uncited_claims:
        problems.append(f"lines with claims but no citation: {report.uncited_claims[:3]}")
    return (not problems, "; ".join(problems))
