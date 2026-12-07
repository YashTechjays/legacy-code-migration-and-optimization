"""Citation checks for model output: a claim survives only if it cites lines the model was
shown (the unit's own span, the evidence of a graph fact, or a cite inside a child summary).

Stricter than the answerer's check: the cited range must lie inside an allowed span, not
just overlap it. A claim without a valid citation is dropped and counted, never kept.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

CITE = re.compile(r"\[([A-Za-z0-9._-]+)/([^\]\s:]+):L(\d+)(?:-L(\d+))?\]")


class Spans:
    """Allowed (repo, path, start, end) ranges."""

    def __init__(self) -> None:
        self._spans: dict[tuple[str, str], list[tuple[int, int]]] = {}

    def add(self, repo: Any, path: Any, start: Any, end: Any = None) -> None:
        if not repo or not path or start is None:
            return
        a = int(start)
        b = int(end or start)
        self._spans.setdefault((str(repo), str(path)), []).append((min(a, b), max(a, b)))

    def add_cite(self, token: str | None) -> None:
        for m in CITE.finditer(token or ""):
            self.add(m.group(1), m.group(2), m.group(3), m.group(4) or m.group(3))

    def covers(self, token: str) -> bool:
        m = CITE.fullmatch(token.strip())
        if not m:
            return False
        a, b = int(m.group(3)), int(m.group(4) or m.group(3))
        if b < a:
            return False
        return any(s <= a and b <= e for s, e in self._spans.get((m.group(1), m.group(2)), []))

    def __len__(self) -> int:
        return sum(len(v) for v in self._spans.values())


@dataclass
class Checked:
    """Model output after the citation check."""

    summary: str
    claims: list[dict[str, str]] = field(default_factory=list)  # {text, cite}
    unknowns: list[str] = field(default_factory=list)
    dropped: list[dict[str, str]] = field(default_factory=list)  # {text, cite, why}
    name: str | None = None  # feature mapper only
    parse_error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "summary": self.summary,
            "claims": self.claims,
            "unknowns": self.unknowns,
            "dropped": self.dropped,
        }
        if self.name is not None:
            out["name"] = self.name
        if self.parse_error:
            out["parse_error"] = self.parse_error
        return out


def parse_json_block(text: str) -> dict[str, Any] | None:
    """The first JSON object in the text (models sometimes wrap it in a code fence)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _strip_cites(text: str) -> str:
    return CITE.sub("", text).strip()


def check_output(text: str, spans: Spans, *, claims_key: str = "claims") -> Checked:
    """Parse {summary|description, claims|rules: [{text, cite}], unknowns, name?} and keep
    only claims whose cite lies inside an allowed span. The free-text summary may not carry
    citations of its own that fail the check: invalid cites are removed from it."""
    data = parse_json_block(text)
    if data is None:
        return Checked(summary="", parse_error="model output was not a JSON object")
    raw_summary = str(data.get("summary") or data.get("description") or "").strip()
    out = Checked(summary=raw_summary)
    for m in CITE.finditer(raw_summary):
        if not spans.covers(m.group(0)):
            out.summary = out.summary.replace(m.group(0), "").strip()
            out.dropped.append({"text": "(summary)", "cite": m.group(0), "why": "outside spans"})
    items = data.get(claims_key) or []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, str):
            found = CITE.search(item)
            claim_text, token = _strip_cites(item), found.group(0) if found else ""
        elif isinstance(item, dict):
            claim_text = _strip_cites(str(item.get("text") or ""))
            token = str(item.get("cite") or "").strip()
        else:
            continue
        if not claim_text:
            continue
        if not token:
            out.dropped.append({"text": claim_text, "cite": "", "why": "no citation"})
        elif not spans.covers(token):
            out.dropped.append({"text": claim_text, "cite": token, "why": "outside spans"})
        else:
            out.claims.append({"text": claim_text, "cite": token})
    unknowns = data.get("unknowns") or []
    out.unknowns = [str(u).strip() for u in unknowns if str(u).strip()][:10]
    if "name" in data:
        out.name = str(data.get("name") or "").strip()[:80] or None
    return out
