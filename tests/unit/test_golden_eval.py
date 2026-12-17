"""Golden-set checks (lma/evals): offline, against answers already committed as evidence."""

from __future__ import annotations

import json
from pathlib import Path

from lma.evals.golden import Case, checks, load_cases, pretty, score

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "lma" / "evals" / "dev" / "golden.yaml"
CASES = {c.id: c for c in load_cases(GOLDEN)}


def _answers(path: Path) -> dict[str, str]:
    recs = [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]
    return {r["question"]: r["answer"] for r in recs if r.get("event") == "answer"}


def test_golden_set_shape() -> None:
    assert 10 <= len(CASES) <= 15  # Week 1 brief: a first golden set of 10-15 cases
    assert {c.project for c in CASES.values()} == {"demo", "oscommerce", "eshop-legacy"}
    for c in CASES.values():
        assert c.must_include or c.must_cite or c.must_not_include or c.expect_unknown, c.id
    assert sum("unknown" in c.tags for c in CASES.values()) >= 3  # "unknown beats a guess"


def test_committed_demo_answers_pass_their_cases() -> None:
    answers = _answers(ROOT / "docs" / "evidence" / "make-demo-run.jsonl")
    for cid in ("demo-orders", "demo-checkout-trace", "demo-dynamic-call", "demo-report-slow"):
        c = CASES[cid]
        res = score(c, answers[c.question], accepted=True)
        assert res.passed, (cid, res.failures)


def test_committed_real_repo_answers_pass_their_cases() -> None:
    ev = ROOT / "docs" / "evidence"
    pairs = {"osc-payment-module": ev / "oscommerce" / "q3-payment-module-unknown.jsonl",
             "eshop-catalog": ev / "eshop-legacy" / "q1-catalog-table.jsonl"}  # fmt: skip
    for cid, path in pairs.items():
        (answer,) = _answers(path).values()
        res = score(CASES[cid], answer, accepted=True)
        assert res.passed, (cid, res.failures)


def test_checks_fail_when_they_should() -> None:
    dyn = CASES["demo-dynamic-call"]
    guess = ("notify_customer() calls notify_by_email to send the email "
             "[shop-web/lib/notify.php:L8-L8].")  # fmt: skip
    res = score(dyn, guess, accepted=True)
    assert not res.passed and any("unknown" in f for f in res.failures)
    leak = score(CASES["demo-secret"], "The key is ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ (secret).")
    assert not leak.passed and any("forbidden" in f for f in leak.failures)
    rejected = score(Case("x", "demo", "q", must_include=("a",)), "a", accepted=False)
    assert rejected.failures == ["citation check rejected the answer"]


def test_citation_prefix_matching() -> None:
    c = Case("x", "p", "q", must_cite=("eshop-mvc/",))
    assert score(c, "x [eshop-mvc/src/A.cs:L1-L2]").passed
    assert not score(c, "x [eshop-webforms/src/A.cs:L1-L2]").passed


def test_checkpoint_threads_are_unique_per_project() -> None:
    """Regression: `lma eval` shares one trace across projects; q1 of osCommerce must not
    resume q1 of the demo (it did: attempts and briefing leaked between questions)."""
    from lma.agents.workflow.session import thread_id

    assert thread_id("r1", "demo", 1) != thread_id("r1", "oscommerce", 1)
    assert thread_id("r1", "demo", 1) != thread_id("r1", "demo", 2)


def test_check_labels_are_readable_and_hide_planted_secrets() -> None:
    assert pretty(r"nothing (?:was )?(?:run|changed)") == "nothing was run or changed"
    assert pretty(r"15 1 \* \* \*|01:15") == "15 1 * * * or 01:15"
    labels = " ".join(c.label for c in checks(CASES["demo-secret"], "", accepted=True))
    for rx in CASES["demo-secret"].must_not_include:
        assert rx not in labels
