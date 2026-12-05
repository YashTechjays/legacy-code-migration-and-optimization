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
