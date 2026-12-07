"""Compare a replay with the recording: status, content type, redirect, body, database diff.
Timestamps are normalised before diffing (CLAUDE.md layer 7); auto-increment ids are not
(the database is reset to the same seed before every case, so ids are deterministic)."""

from __future__ import annotations

import json
import re
from typing import Any

_TS = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?")
_WS = re.compile(r"\s+")


def norm_text(s: str) -> str:
    return _WS.sub(" ", _TS.sub("<ts>", s)).strip()


def norm_json(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: norm_json(x) for k, x in v.items()}
    if isinstance(v, list):
        return [norm_json(x) for x in v]
    if isinstance(v, str):
        return _TS.sub("<ts>", v)
    return v


def body_equal(a: str, b: str, kind: str) -> tuple[bool, str]:
    if kind == "application/json":
        try:
            ja, jb = json.loads(a), json.loads(b)
        except json.JSONDecodeError:
            return norm_text(a) == norm_text(b), "body (not JSON)"
        # strict: types matter ("1" is not 1), key order does not
        return norm_json(ja) == norm_json(jb), "JSON body"
    return norm_text(a) == norm_text(b), "body"


def _side(key: str, v: Any) -> Any:
    """Side effects compared as values: a missing session is an empty one; outbound calls
    compare method, host, path, query and body (headers vary by HTTP client)."""
    if key == "session_after":
        return {k: str(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else x
                for k, x in (v or {}).items()}  # fmt: skip
    return v or []


def compare_case(rec: dict[str, Any], got: dict[str, Any]) -> list[str]:
    out = []
    if rec["status"] != got["status"]:
        out.append(f"status {got['status']} != recorded {rec['status']}")
    if rec["content_type"] != got["content_type"]:
        out.append(f"content-type {got['content_type']!r} != recorded {rec['content_type']!r}")
    if (rec.get("location") or None) != (got.get("location") or None):
        out.append(f"Location {got.get('location')!r} != recorded {rec.get('location')!r}")
    ok, what = body_equal(rec["body"], got["body"], rec["content_type"])
    if not ok:
        out.append(f"{what} differs: got {got['body'][:300]!r}, recorded {rec['body'][:300]!r}")
    for key, what in (
        ("session_after", "session after the request"),
        ("outbound", "calls to other services"),
        ("mail", "mail sent"),
    ):
        if key not in rec:
            continue
        if norm_json(_side(key, rec.get(key))) != norm_json(_side(key, got.get(key))):
            out.append(
                f"{what} differs: got {json.dumps(got.get(key))[:300]}, "
                f"recorded {json.dumps(rec.get(key))[:300]}"
            )
    if norm_json(rec["db_diff"]) != norm_json(got["db_diff"]):
        out.append(
            f"database changes differ: got {json.dumps(got['db_diff'])[:400]}, "
            f"recorded {json.dumps(rec['db_diff'])[:400]}"
        )
    return out


def compare_all(recorded: list[dict[str, Any]], replayed: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {r["id"]: r for r in replayed}
    cases = []
    for rec in recorded:
        got = by_id.get(rec["id"])
        problems = ["no response"] if got is None else compare_case(rec, got)
        response_ok = got is not None and not any(not p.startswith("database") for p in problems)
        db_ok = got is not None and not any(p.startswith("database") for p in problems)
        cases.append(
            {
                "id": rec["id"],
                "hidden": rec.get("hidden", False),
                "ok": not problems,
                "response_ok": response_ok,
                "db_ok": db_ok,
                "problems": problems,
                "ms_legacy": rec.get("ms"),
                "ms_new": got.get("ms") if got else None,
            }
        )
    return {
        "cases": cases,
        "total": len(cases),
        "passed": sum(c["ok"] for c in cases),
        "responses_ok": all(c["response_ok"] for c in cases),
        "db_ok": all(c["db_ok"] for c in cases),
        "hidden_failed": [c["id"] for c in cases if c["hidden"] and not c["ok"]],
        "visible_failed": [c["id"] for c in cases if not c["hidden"] and not c["ok"]],
    }
