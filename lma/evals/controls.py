"""Negative controls for the eval scorer: inputs that must score 0.

1. Wrong answer: a confident answer about a function that does not exist, with fake
   citations. Scored on content alone (no citation guardrail verdict), it must fail every
   case; scored k times, the repeat statistics must show 0 accuracy, pass@k 0, no flaky case.
2. Fake citations: a recorded passing answer with every citation moved to a file that
   does not exist. Every case with `must_cite` must flip to fail and citation precision
   must drop to 0 for every case that lists relevant paths.

A case that still passes is a case the scorer cannot tell from a wrong answer.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from lma.agents.citations import CITE
from lma.evals.golden import Case
from lma.evals.metrics import case_metrics

WRONG_ANSWER = (
    "The work is done by `zz_ghost_handler()`, which posts to `/zz/ghost` and stores the "
    "result in table `zz_ghost_rows` [zz-fake-repo/ghost/handler.php:L1-L9].\n"
    "- It is called from `zz_ghost_main()` [zz-fake-repo/ghost/main.php:L3-L4].\n"
    "- Configuration lives in `ZZ_GHOST_SETTING` [zz-fake-repo/ghost/config.php:L2-L2]."
)
FAKE_CITE = "[zz-fake-repo/ghost/nowhere.php:L1-L1]"


def fake_citations(text: str) -> str:
    """The same answer with every citation pointing at a file that does not exist."""
    return CITE.sub(FAKE_CITE, text)


def control_rows(
    cases: Sequence[Case], text: str | None, k: int, accepted: bool | None = None,
    answers: dict[str, str] | None = None,
) -> list[dict[str, Any]]:  # fmt: skip
    """k trials per case, scored like `lma eval` rows (agent and baseline sides get the
    same text). `answers` (case id -> text) overrides `text` per case."""
    rows = []
    for c in cases:
        body = (answers or {}).get(c.id, text or "")
        m = case_metrics(c, body, accepted)
        for rep in range(1, k + 1):
            rows.append({"id": c.id, "repeat": rep, "project": c.project, "tags": list(c.tags),
                         "agent": m, "baseline": m, "cost_usd": 0.0, "seconds": 0.0})  # fmt: skip
    return rows


def survivors(rows: Sequence[dict[str, Any]]) -> list[str]:
    """Case ids that passed a control (should be none)."""
    return sorted({r["id"] for r in rows if r["agent"]["pass"]})
