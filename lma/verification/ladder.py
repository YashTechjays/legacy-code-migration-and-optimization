"""The verification ladder for one unit (CLAUDE.md layer 7) and the unit's status.

    1 compile        the migrated unit builds on the target (sandbox)
    2 tests          the existing tests that cover the unit pass, and were not weakened
    3 recorded       characterization tests from recorded traffic
    4 db diff        database state after the same actions is identical
    5 second model   a different model reviewed the change
    6 ui parity      screens match (Playwright)
    7 performance    no regression against a baseline

A rung is `ran` only if the check was actually executed; otherwise `reason` says why it
did not run. Status (never stronger than the evidence):
    failed        the build failed, or a covering test failed
    needs-review  it builds (and tests pass, if any ran) but a guard fired
    verified      rungs 1 and 2 ran and passed, guards clean
    compiles      rung 1 passed, no test covers the unit (never called verified)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

RUNGS = (
    (1, "compile", "builds on .NET 10 in the sandbox"),
    (2, "tests", "existing tests covering the unit pass, unchanged"),
    (3, "recorded", "characterization tests from recorded traffic"),
    (4, "db-diff", "database diff"),
    (5, "second-model", "second-model review"),
    (6, "ui-parity", "UI parity"),
    (7, "performance", "performance baseline"),
)
DEFAULT_NOT_RUN = {
    3: "no recorded traffic for this project (traffic recording is not approved)",
    4: "no database snapshot (DB snapshots are not approved; the database is kept as is)",
    5: "no second model approved yet (open decision: Gemini pending client approval)",
    6: "not a UI unit, or UI parity runs are not built for this path",
    7: "no performance baseline (optimization comes after parity)",
}


@dataclass
class Rung:
    n: int
    name: str
    what: str
    ran: bool = False
    passed: bool | None = None
    detail: str = ""
    reason: str = ""  # why it did not run


@dataclass
class Ladder:
    rungs: list[Rung] = field(default_factory=list)

    @classmethod
    def new(cls) -> Ladder:
        return cls(
            [Rung(n, name, what, reason=DEFAULT_NOT_RUN.get(n, "")) for n, name, what in RUNGS]
        )

    def rung(self, n: int) -> Rung:
        return self.rungs[n - 1]

    def record(self, n: int, passed: bool, detail: str) -> None:
        r = self.rung(n)
        r.ran, r.passed, r.detail, r.reason = True, passed, detail, ""

    def skip(self, n: int, reason: str) -> None:
        r = self.rung(n)
        r.ran, r.passed, r.detail, r.reason = False, None, "", reason

    def as_list(self) -> list[dict[str, Any]]:
        return [asdict(r) for r in self.rungs]


def status_for(ladder: Ladder, guards_fired: list[str], required: tuple[int, ...] = (1, 2)) -> str:
    """`required`: the rungs that make a unit verified on its path (Mode A: compile + the
    existing tests; Mode B: compile + recorded behaviour + database diff)."""
    c = ladder.rung(1)
    if not c.ran or not c.passed:
        return "failed"
    if any(ladder.rung(n).ran and not ladder.rung(n).passed for n in required):
        return "failed"
    if guards_fired:
        return "needs-review"
    return (
        "verified"
        if all(ladder.rung(n).ran and ladder.rung(n).passed for n in required)
        else "compiles"
    )
