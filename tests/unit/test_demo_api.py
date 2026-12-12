"""Demo UI backend (lma/api/demo.py): offline, with a fake workflow session."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from lma.agents.trace import RunTrace
from lma.agents.workflow.session import QuestionOutcome, SessionOptions
from lma.api import demo
from lma.config import Settings
from lma.evals.golden import load_cases

CASES = {c.id: c for c in load_cases(demo.GOLDEN)}
BRIEF = "orders is written by shop-web"


def _fake_session(answer: str, accepted: bool = True) -> Any:
    async def run_session(
        settings: Settings, project: str, questions: list[str], trace: RunTrace,
        opts: SessionOptions,
    ) -> list[QuestionOutcome]:  # fmt: skip
        trace.emit("run_start", project=project, nodes={"answerer": "fake"}, checkpointer="memory",
                   questions=1, provider="fake")  # fmt: skip
        trace.emit("tool_call", node="answerer", worker="fake", tool="find_db_usage",
                   args={"table": "orders"}, result_chars=10, latency_ms=1.0, evidence=1,
                   redactions=0, error=None)  # fmt: skip
        state = {"answer": answer, "accepted": accepted, "attempts": 1,
                 "path": ["planner", "answerer"], "citations": {"total": 1, "valid": 1},
                 "briefing": [{"node": "contract", "lines": [BRIEF]}]}  # fmt: skip
        return [QuestionOutcome(questions[0], state, 0.5, {"total_tokens": 10})]

    return run_session


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(demo, "RUNS_DIR", tmp_path)
    return TestClient(demo.create_app(Settings()))


def _events(resp: Any) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in resp.text.splitlines() if ln.strip()]


def test_page_cases_and_scoreboard(client: TestClient) -> None:
    assert "Legacy Migration Agent" in client.get("/").text
    cases = client.get("/api/cases").json()["cases"]
    assert {c["id"] for c in cases} == set(CASES)
    rec = next(c for c in cases if c["id"] == "demo-orders")["recorded"]
    assert rec["agent_pass"] and all(ch["passed"] for ch in rec["checks"])
    runs = client.get("/api/scoreboard").json()["runs"]
    assert runs and runs[-1]["agent"]["total"] == len(CASES)


def test_planted_secrets_never_reach_the_page(client: TestClient) -> None:
    body = client.get("/api/cases").text
    for rx in CASES["demo-secret"].must_not_include:
        assert rx not in body  # neither in check labels nor in expectations


def test_run_streams_trace_then_scored_result(client: TestClient,
                                              monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    case = CASES["demo-dynamic-call"]
    answer = (
        "The target is unknown, built at runtime; candidates are not proven "
        "[shop-web/lib/notify.php:L8-L8]."
    )
    monkeypatch.setattr(demo, "run_session", _fake_session(answer))
    resp = client.post("/api/run", json={"project": "demo", "question": case.question,
                                         "case_id": case.id})  # fmt: skip
    evs = _events(resp)
    assert [e["event"] for e in evs][:3] == ["accepted", "run_start", "tool_call"]
    res = evs[-1]
    assert res["event"] == "result" and res["case_id"] == case.id
    assert res["agent_pass"] is True and res["baseline_pass"] is False
    assert res["briefing"] == [BRIEF]
    assert Path(demo.RUNS_DIR / Path(res["trace"]).name).exists()  # trace kept in runs/


def test_edited_question_is_not_scored_and_answers_are_redacted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    leak = "key ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ"
    monkeypatch.setattr(demo, "run_session", _fake_session(leak))
    resp = client.post("/api/run", json={"project": "demo", "question": "something else?",
                                         "case_id": "demo-secret"})  # fmt: skip
    res = _events(resp)[-1]
    assert "agent_checks" not in res
    assert "9fQ2mX7pL4vT8rW1" not in resp.text


def test_bad_requests(client: TestClient) -> None:
    assert client.post("/api/run", json={"project": "nope", "question": "abc"}).status_code == 400
    bad_case = {"project": "oscommerce", "question": "abc", "case_id": "demo-orders"}
    assert client.post("/api/run", json=bad_case).status_code == 400
    bad_worker = {"project": "demo", "question": "abc", "worker": "rm -rf"}
    assert client.post("/api/run", json=bad_worker).status_code == 400
    assert (
        client.get("/api/source", params={"project": "x", "repo": "r", "path": "p"}).status_code
        == 404
    )


def test_one_run_at_a_time(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    gate = threading.Event()

    async def slow(settings: Settings, project: str, questions: list[str], trace: RunTrace,
                   opts: SessionOptions) -> list[QuestionOutcome]:  # fmt: skip
        gate.wait(5)
        return [QuestionOutcome(questions[0], {"answer": "x"}, 0.1, {})]

    monkeypatch.setattr(demo, "run_session", slow)
    results: list[int] = []
    t = threading.Thread(
        target=lambda: results.append(
            client.post("/api/run", json={"project": "demo", "question": "first?"}).status_code
        )
    )
    t.start()
    for _ in range(100):
        if client.get("/api/busy").json()["busy"]:
            break
        threading.Event().wait(0.02)
    second = client.post("/api/run", json={"project": "demo", "question": "second?"})
    gate.set()
    t.join(5)
    assert second.status_code == 409 and results == [200]


# ---- harness guards tab -------------------------------------------------------------------

EVIDENCE = Path(demo.REPO_ROOT) / "docs" / "evidence"


def _trace(name: str) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in (EVIDENCE / name).read_text().splitlines() if ln.strip()]


def test_guard_list_is_complete_and_public(client: TestClient) -> None:
    from lma.api import guards

    body = client.get("/api/guards").json()
    assert body["project"] == "demo" and [g["id"] for g in body["guards"]] == list(guards.BY_ID)
    assert {g["kind"] for g in body["guards"]} == {"run", "tool"}
    for g in body["guards"]:
        assert g["what"] and g["trigger"] and g["expect"] and g["component"][:2].isdigit()
        assert g["question"] if g["kind"] == "run" else g["tool"], g["id"]


def test_verdicts_on_the_committed_live_traces() -> None:
    """The verdict code against real traces: each guard fires on its own trace, and does not
    fire on a normal run."""
    from lma.api.guards import BY_ID, is_hit, verdict

    normal = _trace("harness/ask-default-cap.jsonl")
    for gid, name, words in (
        ("cost-cap", "harness/ask-cost-cap-0.03.jsonl", "no retry started"),
        ("loop", "harness/loop-blocked-live.jsonl", "1 blocked as a repeat"),
        ("timeout", "harness/tool-timeout-live.jsonl", "9 tool call(s) stopped"),
    ):
        events = _trace(name)
        fired, detail = verdict(BY_ID[gid], events, finished=True)
        assert fired and words in detail, (gid, detail)
        assert any(is_hit(BY_ID[gid], e) for e in events)
        assert verdict(BY_ID[gid], normal, finished=True)[0] is False, gid
    # a crash after the timeouts is not a pass
    assert verdict(BY_ID["timeout"], _trace("harness/tool-timeout-live.jsonl"), False)[0] is False


def test_verdicts_for_retry_approval_redaction_and_bad_input() -> None:
    from lma.api.guards import BY_ID, verdict

    check = lambda attempt, passed: {"event": "citation_check", "attempt": attempt,  # noqa: E731
                                     "passed": passed, "valid": 5, "total": 5}  # fmt: skip
    assert verdict(BY_ID["citation-retry"], [check(1, False), check(2, True)], True)[0]
    assert not verdict(BY_ID["citation-retry"], [check(1, True)], True)[0]
    assert not verdict(BY_ID["citation-retry"], [check(1, False)], True)[0]

    asked = {"event": "approval_requested", "plan": {}}
    ok = {"event": "approval", "approved": True}
    answerer = {"event": "node_start", "node": "answerer"}
    assert verdict(BY_ID["approval"], [asked, ok, answerer], True)[0]
    assert not verdict(BY_ID["approval"], [answerer, asked, ok], True)[0]  # too late
    assert not verdict(BY_ID["approval"], [answerer], True)[0]

    call = {"event": "tool_call", "tool": "search_code", "redactions": 2, "error": None,
            "output": "key = [REDACTED:secret]"}  # fmt: skip
    assert verdict(BY_ID["redaction"], [call], True, ("hunter2",))[0]
    assert not verdict(BY_ID["redaction"], [{**call, "output": "key = hunter2"}], True,
                       ("hunter2",))[0]  # fmt: skip
    assert not verdict(BY_ID["redaction"], [{**call, "redactions": 0}], True)[0]

    bad = {"event": "tool_call", "tool": "get_neighbourhood", "error": "depth: must be <= 3"}
    fired, detail = verdict(BY_ID["bad-input"], [bad], True)
    assert fired and "depth" in detail
    assert not verdict(BY_ID["bad-input"], [{**bad, "error": None}], True)[0]


def test_guard_run_streams_trace_marks_hits_and_ends_with_a_verdict(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    async def run_session(
        settings: Settings, project: str, questions: list[str], trace: RunTrace,
        opts: SessionOptions,
    ) -> list[QuestionOutcome]:  # fmt: skip
        import os

        seen.update(project=project, cap=opts.max_cost_usd,
                    timeout=os.environ.get("LMA_TOOL_TIMEOUT_S"))  # fmt: skip
        trace.emit("run_start", project=project, nodes={}, checkpointer="memory", provider="fake")
        trace.emit("worker_stopped", node="answerer", reason="budget_exceeded", turns=2,
                   cost_usd=0.036, budget_usd=0.03)  # fmt: skip
        state = {"answer": "", "accepted": False, "attempts": 1}
        return [QuestionOutcome(questions[0], state, 0.5, {"cost_usd": 0.036, "tool_calls": 1})]

    monkeypatch.setattr(demo, "run_session", run_session)
    events = _events(client.post("/api/guards/run", json={"id": "cost-cap"}))
    assert events[0]["event"] == "accepted" and events[0]["guard"] == "cost-cap"
    assert [e.get("guard_hit") for e in events if e["event"] == "worker_stopped"] == [True]
    last = events[-1]
    assert last["event"] == "guard_result" and last["fired"] and "$0.036" in last["detail"]
    assert seen == {"project": "demo", "cap": 0.03, "timeout": None}

    events = _events(client.post("/api/guards/run", json={"id": "timeout"}))
    assert seen["timeout"] == "0.001" and events[-1]["fired"] is False  # nothing timed out here
    import os

    assert os.environ.get("LMA_TOOL_TIMEOUT_S") is None  # put back after the run
    assert client.post("/api/guards/run", json={"id": "nope"}).status_code == 404
    assert client.get("/api/busy").json() == {"busy": False}


def test_tool_guard_runs_without_a_model(client: TestClient,
                                         monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    from lma.api import guards

    async def fake(guard: guards.Guard, store: Any) -> dict[str, Any]:
        return {"event": "tool_call", "node": "(no model)", "worker": "direct",
                "tool": guard.tool, "args": guard.args, "result_chars": 40, "latency_ms": 1.0,
                "evidence": 0, "redactions": 0, "error": "depth: Input should be <= 3",
                "output": "depth: Input should be <= 3"}  # fmt: skip

    monkeypatch.setattr(guards, "run_tool_guard", fake)
    events = _events(client.post("/api/guards/run", json={"id": "bad-input"}))
    call = next(e for e in events if e["event"] == "tool_call")
    assert call["guard_hit"] and events[-1]["fired"] and "depth" in events[-1]["detail"]
