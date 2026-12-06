"""Rung 5 second-model review (D25): gating, vendor rule, never-pass rule, redaction."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from lma.gateway import routes
from lma.gateway.oneshot import Completion, complete
from lma.gateway.routes import ModelRoute
from lma.ingest.manifest import Manifest
from lma.verification.ladder import Ladder, status_for
from lma.verification.review import (
    MAX_CHARS,
    Reviewer,
    apply_review,
    build_prompt,
    parse_review,
    vendor,
)


def _ladder_compiles() -> Ladder:
    lad = Ladder.new()
    lad.record(1, True, "0 errors")
    lad.skip(2, "no test project references this unit")
    return lad


def _verified() -> Ladder:
    lad = _ladder_compiles()
    lad.record(2, True, "8/8 passed")
    return lad


def _fake(answer: dict[str, Any] | str) -> Any:
    async def completer(system: str, prompt: str) -> Completion:
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return Completion(text=text, model="gemini:test-model", input_tokens=10, output_tokens=5)

    return completer


def test_manifest_needs_a_named_approver() -> None:
    base = {"project": "p", "repos": []}
    assert Manifest(**base).second_model is None
    with pytest.raises(ValidationError):
        Manifest(**base, second_model={"model": "gemini:x", "approved_by": " "})
    m = Manifest(**base, second_model={"model": "gemini:x", "approved_by": "client QA lead"})
    assert m.second_model is not None and m.second_model.approved_by == "client QA lead"


def test_not_run_without_approval_same_vendor_or_key(monkeypatch: pytest.MonkeyPatch) -> None:
    r = Reviewer.for_manifest(Manifest(project="p", repos=[]), "claude-opus-5-5")
    assert not r.available and "no second model approved" in r.reason
    same = Reviewer("claude-sonnet-5-5", "x", worker_model="claude-opus-5-5")
    assert not same.available and "same vendor" in same.reason
    monkeypatch.setattr(routes, "lookup_secret", lambda _name: None)
    nokey = Reviewer("gemini:some-model", "x", worker_model="claude-opus-5-5")
    assert not nokey.available and "GEMINI_API_KEY" in nokey.reason


def test_vendor_from_model_names() -> None:
    assert vendor("gemini:gemini-x") == "google"
    assert vendor("openrouter:google/gemini-x") == "google"
    assert vendor("openrouter:anthropic/claude-x") == "anthropic"
    assert vendor("claude-opus-5-5") == "anthropic"
    assert vendor("ollama:qwen3") == "alibaba"


async def test_clean_review_adds_evidence_but_never_verifies() -> None:
    r = Reviewer(
        "gemini:m",
        "client",
        "claude-opus-5-5",
        completer=_fake({"verdict": "equivalent", "findings": []}),
    )
    out = await r.review("Shop.Data", "B1", {"a.cs": "x"}, {"a.cs": "y"}, {})
    lad, fired = _ladder_compiles(), []
    apply_review(lad, fired, out)
    assert lad.rung(5).ran and lad.rung(5).passed and not fired
    assert status_for(lad, fired) == "compiles"  # rung 5 cannot lift compiles to verified


async def test_differences_and_inconclusive_go_to_a_person() -> None:
    finding = {"file": "a.cs", "line": 3, "severity": "high"}
    finding |= {"legacy": "rounds half away from zero", "migrated": "rounds half to even"}
    diff = {"verdict": "differences", "findings": [finding]}
    for answer, word in ((diff, "difference"), ("I think it's fine", "inconclusive")):
        r = Reviewer("gemini:m", "client", "claude-opus-5-5", completer=_fake(answer))
        out = await r.review("Shop.Core", "B1", {"a.cs": "x"}, {"a.cs": "y"}, {})
        lad, fired = _verified(), []
        apply_review(lad, fired, out)
        assert status_for(lad, fired) == "needs-review"
        assert any(word in f for f in fired)
    assert (
        parse_review('{"verdict":"equivalent","findings":[{"file":"a"}]}').verdict == "differences"
    )


async def test_call_failure_is_not_run_not_pass() -> None:
    async def boom(system: str, prompt: str) -> Completion:
        raise OSError("network down")

    out = await Reviewer("gemini:m", "c", None, completer=boom).review("U", "B1", {}, {}, {})
    lad, fired = _verified(), []
    apply_review(lad, fired, out)
    assert not lad.rung(5).ran and "network down" in lad.rung(5).reason
    assert status_for(lad, fired) == "verified"  # the real checks still decide


def test_prompt_marks_data_and_truncation() -> None:
    p, partial = build_prompt("U", "B1", {"a.php": "<?php echo 1;"}, {"app/a.py": "x = 1"}, {})
    assert "<legacy>" in p and "<migrated>" in p and not partial
    _, partial = build_prompt("U", "B1", {"a.php": "x" * MAX_CHARS}, {}, {})
    assert partial


async def test_oneshot_redacts_and_reports_unpriced_cost() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"verdict":"equivalent"}'}}],
                  "usage": {"prompt_tokens": 120, "completion_tokens": 7}},
        )  # fmt: skip

    route = ModelRoute(
        "gemini", "gemini-test", "openai",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        key_name="GEMINI_API_KEY", api_key=SecretStr("k"),
    )  # fmt: skip
    c = await complete(
        route, "sys", "$db_password = 'Sup3r-Secret-Value';", transport=httpx.MockTransport(handler)
    )
    assert seen["url"].endswith("/v1beta/openai/chat/completions")
    assert "Sup3r-Secret-Value" not in json.dumps(seen["body"]) and c.redactions == 1
    assert (c.input_tokens, c.output_tokens, c.cost_usd) == (120, 7, None)
