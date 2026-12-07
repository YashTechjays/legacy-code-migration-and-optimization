"""Mode B session priming, HTTP stubs and mail capture: spec, cases, compare, helpers."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from lma.modeb.compare import compare_case
from lma.modeb.harness import stub_responses
from lma.modeb.skeleton import session as sess
from lma.modeb.spec import EndpointSpec, http_stubs, make_cases, session_values

CHECKOUT = """
define('BILLING_URL', 'http://billing.internal');
function notify_customer($order_id, $channel) {
    $handler = 'notify_by_' . $channel;
    $handler($order_id);
}
function notify_by_email($id) { mail('a@example.com', 'x', 'y'); }
function notify_by_sms($id) { error_log('sms'); }
"""


def _edge(url: str, dst: str) -> Any:
    return SimpleNamespace(props={"url": url, "method": "POST"}, dst=dst)


def test_session_values_come_from_ids_and_real_dispatch_targets() -> None:
    vals = session_values(["user_id", "notify_channel", "theme"], CHECKOUT)
    assert vals["user_id"] == ["1", "2"]
    assert vals["notify_channel"] == ["email", "sms"]  # functions that exist, not guesses
    assert vals["theme"] == ["theme-1", "theme-2"]


def test_http_stubs_and_what_stays_with_a_person() -> None:
    edge = _edge("http://billing.internal/api/invoice", "Endpoint:billing-api:ANY /api/invoice")
    stubs, problem = http_stubs(CHECKOUT, [edge])
    assert problem == ""
    assert stubs[0]["host"] == "billing.internal" and stubs[0]["port"] == 80
    assert stubs[0]["calls"][0]["endpoint"].endswith("/api/invoice")
    # HTTPS is stubbed now (TLS stub, throwaway CA); see test_modeb_https_login.py
    stubs, problem = http_stubs("$ch = curl_init('https://pay.example.com/charge');", [])
    assert problem == "" and stubs[0]["scheme"] == "https" and stubs[0]["port"] == 443
    _, problem = http_stubs("$ch = curl_init($url);", [])
    assert "built from $url" in problem and "needs a person" in problem


def test_session_cases_include_alternatives_and_no_session() -> None:
    spec = EndpointSpec("p", "shop", "/checkout.php", "checkout.php", "^checkout", "ANY")
    spec.inputs = {"POST": ["total"], "SESSION": ["user_id", "notify_channel"]}
    spec.session = True
    spec.session_values = {"user_id": ["1", "2"], "notify_channel": ["email", "sms"]}
    cases = make_cases(spec)
    by_id = {c.id: c for c in cases}
    assert by_id["post-0"].session == {"user_id": "1", "notify_channel": "email"}
    assert by_id["session-1"].session == {"user_id": "2", "notify_channel": "sms"}
    assert by_id["no-session"].session is None
    assert any(c.hidden for c in cases)


def _rec(**kw: Any) -> dict[str, Any]:
    base = {"status": 302, "content_type": "text/html", "location": "t.php", "body": "",
            "db_diff": {}}  # fmt: skip
    return base | kw


def test_compare_checks_session_outbound_and_mail() -> None:
    call = {"method": "POST", "host": "billing.internal", "path": "/api/invoice", "query": {},
            "body": {"order_id": "4"}}  # fmt: skip
    mail = [{"to": "a@example.com", "subject": "Order 4", "body": "Thanks"}]
    rec = _rec(session_after={"user_id": "1"}, outbound=[call], mail=mail)
    assert compare_case(rec, _rec(session_after={"user_id": 1}, outbound=[call], mail=mail)) == []
    wrong = compare_case(rec, _rec(session_after={}, outbound=[], mail=[]))
    assert {p.split(" differs")[0] for p in wrong} == {
        "session after the request",
        "calls to other services",
        "mail sent",
    }
    # old recordings without these keys are compared as before
    assert compare_case(_rec(), _rec(session_after={"x": "1"})) == []
    assert compare_case(_rec(session_after={}), _rec()) == []  # no session == empty session


def test_stub_answers_with_the_called_endpoints_recording(tmp_path: Path) -> None:
    spec = EndpointSpec("p", "shop", "/checkout.php", "checkout.php", "^checkout", "ANY")
    spec.stubs = [{"base": "http://billing.internal", "host": "billing.internal", "port": 80,
                   "calls": [{"url": "http://billing.internal/api/invoice", "method": "POST",
                              "endpoint": "Endpoint:billing-api:ANY /api/invoice"}]}]  # fmt: skip
    assert stub_responses(spec, tmp_path)[0]["responses"][0]["source"] == "default stub"
    results = [
        {"status": 400, "content_type": "application/json", "body": "x"},
        {"status": 200, "content_type": "application/json", "body": '{"invoice_id":"7"}'},
    ]
    (tmp_path / "billing-api-api-invoice.json").write_text(json.dumps({"results": results}))
    r = stub_responses(spec, tmp_path)[0]["responses"][0]
    assert r["path"] == "/api/invoice" and r["body"] == '{"invoice_id":"7"}'
    assert r["source"].startswith("recorded response of Endpoint:billing-api")


def test_session_helper_round_trip_and_cookie_check(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SESSION_DIR", str(tmp_path))
    req = SimpleNamespace(cookies={"PHPSESSID": "abc123"})
    (tmp_path / "sess_abc123").write_bytes(b'user_id|s:1:"1";cart|a:1:{s:3:"sku";i:2;}n|N;ok|b:1;')
    data = sess.load(req)  # type: ignore[arg-type]
    assert data == {"user_id": "1", "cart": {"sku": 2}, "n": None, "ok": True}
    data["last_order"] = 4
    sess.save(req, data)  # type: ignore[arg-type]
    assert sess.load(req)["last_order"] == 4  # type: ignore[arg-type]
    bad = SimpleNamespace(cookies={"PHPSESSID": "../../etc/passwd"})
    assert sess.load(bad) == {}  # type: ignore[arg-type]
    sess.save(bad, {"x": 1})  # type: ignore[arg-type]
    assert not (tmp_path.parent / "etc").exists()
