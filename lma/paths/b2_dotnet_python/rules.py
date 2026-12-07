"""B2 rule pack (Mode B): case values per C# type, guidance for the agent, guards on the port.

Deterministic: `detect` regexes run over the C# an endpoint executes and pick the guidance
the agent sees; `guard` regexes run over the migrated Python and flag the port for review.
No model decides which rule applies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any

import yaml

RULES_FILE = Path(__file__).with_name("rules.yaml")


@dataclass(frozen=True)
class Rule:
    id: str
    area: str
    detect: re.Pattern[str]
    guidance: str
    guard: re.Pattern[str] | None = None
    guard_message: str = ""

    def as_spec(self) -> dict[str, str]:
        return {"id": self.id, "area": self.area, "guidance": self.guidance}


@dataclass(frozen=True)
class RulePack:
    version: str
    rules: tuple[Rule, ...]
    cases: dict[str, list[dict[str, str]]]

    def matching(self, csharp: str) -> list[Rule]:
        return [r for r in self.rules if r.detect.search(csharp)]

    def guards(self, rule_ids: list[str], python: str) -> list[str]:
        """Guard messages for the rules that applied to the endpoint, where the port matches."""
        out = []
        for r in self.rules:
            if r.id in rule_ids and r.guard is not None:
                m = r.guard.search(python)
                if m:
                    line = python.count("\n", 0, m.start()) + 1
                    out.append(f"rule {r.id}: {r.guard_message} (app code line {line})")
        return out

    def values(self, kind: str, today: date | None = None, seed: str = "") -> list[tuple[str, str]]:
        """(value, why) for a parameter kind, placeholders filled in."""
        today = today or date.today()

        def fill(v: str) -> str:
            v = re.sub(
                r"\{today-(\d+)\}",
                lambda m: (today - timedelta(days=int(m.group(1)))).isoformat(),
                v,
            )
            v = v.replace("{today}", today.isoformat()).replace("{year}", str(today.year))
            return v.replace("{seed}", seed)

        return [(fill(c["v"]), c.get("why", "")) for c in self.cases.get(kind, [])]


def _rule(d: dict[str, Any]) -> Rule:
    g = d.get("guard") or {}
    return Rule(
        id=d["id"],
        area=d["area"],
        detect=re.compile(d["detect"]),
        guidance=" ".join(str(d["guidance"]).split()),
        guard=re.compile(g["python"]) if g else None,
        guard_message=g.get("message", ""),
    )


@cache
def load_rule_pack(path: Path = RULES_FILE) -> RulePack:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return RulePack(
        version=str(data.get("version", "0")),
        rules=tuple(_rule(r) for r in data.get("rules", [])),
        cases={k: list(v) for k, v in (data.get("cases") or {}).items()},
    )
