"""Compare a replay with the recording: status, content type, redirect, body, database diff.
Timestamps are normalised before diffing (CLAUDE.md layer 7); auto-increment ids are not
(the database is reset to the same seed before every case, so ids are deterministic).
W3C trace ids (ASP.NET Core ProblemDetails `traceId`) are generated per request: masked.

Strict mode (B2, .NET sources): JSON numbers are compared as written (System.Text.Json
writes a decimal with its scale: 2.50 is not 2.5), and only timestamps near the time of
the request are masked, keeping their shape (T or space, fraction, 'Z'); timestamps that
come from the seed must be identical.

A case with `steps` (a login flow: several requests, one cookie jar) is compared step by
step with the same checks; a problem names the step it was found in."""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from typing import Any

_TS = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?")
_WS = re.compile(r"\s+")
_TRACE = re.compile(r"\b00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}\b")
# a timestamp with its optional fraction and offset (strict mode)
_TS_FULL = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})([ T])(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})?"
)
NEAR_NOW_S = 2 * 3600  # a timestamp this close to the request time is "now": masked


_ASPNET_ERROR = re.compile(r"Server Error in '[^']*' Application\.")
_TITLE = re.compile(r"<title>(.*?)</title>", re.I | re.S)
ERROR_PAGE = "[ASP.NET error page] "


def error_page(status: int, content_type: str, body: str) -> str | None:
    """The title of ASP.NET's own error page (an unhandled exception or an HTTP error the
    framework answered), or None. Such a page is written by the runtime, not by the app:
    stack traces, file paths and version lines. A recording keeps its title only."""
    if status < 400 or "html" not in content_type or not _ASPNET_ERROR.search(body):
        return None
    m = _TITLE.search(body)
    return html.unescape(_WS.sub(" ", m.group(1)).strip()) if m else ""


def squash_error_pages(results: list[dict[str, Any]]) -> None:
    """Replace recorded ASP.NET error pages by a marker + title (steps too)."""
    for r in results:
        squash_error_pages(r.get("steps") or [])
        title = error_page(r["status"], r.get("content_type", ""), r.get("body", ""))
        if title is not None:
            r["body"], r["error_page"] = ERROR_PAGE + title, True


def norm_text(s: str) -> str:
    return _WS.sub(" ", _TS.sub("<ts>", _TRACE.sub("<trace>", s))).strip()


def norm_json(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: norm_json(x) for k, x in v.items()}
    if isinstance(v, list):
        return [norm_json(x) for x in v]
    if isinstance(v, str):
        return _TS.sub("<ts>", _TRACE.sub("<trace>", v))
    return v


def _mask_now(s: str, at: float | None) -> str:
    """Strict mode: mask timestamps within NEAR_NOW_S of `at` (epoch seconds), keeping the
    shape; with no `at`, every timestamp is masked (shape kept)."""

    def one(m: re.Match[str]) -> str:
        if at is not None:
            try:
                y, mo, d, h, mi, sec = (int(m.group(i)) for i in (1, 2, 3, 5, 6, 7))
                ts = datetime(y, mo, d, h, mi, sec, tzinfo=UTC)
            except ValueError:
                return m.group(0)
            if abs(ts.timestamp() - at) > NEAR_NOW_S:
                return m.group(0)
        frac = ".f" if m.group(8) else ""
        return f"<now 9999-99-99{m.group(4)}99:99:99{frac}{m.group(9) or ''}>"

    return _TS_FULL.sub(one, _TRACE.sub("<trace>", s))


def norm_strict(v: Any, at: float | None) -> Any:
    if isinstance(v, dict):
        return {k: norm_strict(x, at) for k, x in v.items()}
    if isinstance(v, list):
        return [norm_strict(x, at) for x in v]
    if isinstance(v, str):
        return _mask_now(v, at)
    return v


def _num(text: str) -> tuple[str, str]:
    return ("#number", text)


def is_json(kind: str) -> bool:
    return kind == "application/json" or kind.endswith("+json")


def body_equal(
    a: str,
    b: str,
    kind: str,
    strict: bool = False,
    at_a: float | None = None,
    at_b: float | None = None,
) -> tuple[bool, str]:
    if is_json(kind):
        try:
            if strict:  # numbers as written: 2.50 != 2.5, 1 != 1.0
                ja = json.loads(a, parse_float=_num, parse_int=_num)
                jb = json.loads(b, parse_float=_num, parse_int=_num)
            else:
                ja, jb = json.loads(a), json.loads(b)
        except json.JSONDecodeError:
            return norm_text(a) == norm_text(b), "body (not JSON)"
        if strict:
            return norm_strict(ja, at_a) == norm_strict(jb, at_b), "JSON body (numbers as written)"
        # types matter ("1" is not 1), key order does not
        return norm_json(ja) == norm_json(jb), "JSON body"
    return norm_text(a) == norm_text(b), "body"


def _side(key: str, v: Any, keep_scheme: bool = True) -> Any:
    """Side effects compared as values: a missing session is an empty one; outbound calls
    compare method, scheme, host, path, query and body (headers vary by HTTP client).
    Recordings made before the scheme was recorded compare without it."""
    if key == "session_after":
        return {k: str(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else x
                for k, x in (v or {}).items()}  # fmt: skip
    if key == "outbound" and not keep_scheme:
        return [{k: x for k, x in c.items() if k != "scheme"} for c in v or []]
    return v or []


def _has_scheme(calls: Any) -> bool:
    return any("scheme" in c for c in calls or [])


def compare_case(rec: dict[str, Any], got: dict[str, Any], strict: bool = False) -> list[str]:
    out = []
    if rec.get("steps"):
        mine, theirs = rec["steps"], got.get("steps") or []
        if len(theirs) != len(mine):
            out.append(f"sequence: {len(theirs)} step(s) answered, recorded {len(mine)}")
        for i, (a, b) in enumerate(zip(mine, theirs, strict=False), 1):
            label = f"step {i} ({a.get('method')} {a.get('path')})"
            out += [f"{label}: {x}" for x in compare_case(a, b, strict)]
    if rec["status"] != got["status"]:
        out.append(f"status {got['status']} != recorded {rec['status']}")
    if rec["content_type"] != got["content_type"]:
        out.append(f"content-type {got['content_type']!r} != recorded {rec['content_type']!r}")
    if (rec.get("location") or None) != (got.get("location") or None):
        out.append(f"Location {got.get('location')!r} != recorded {rec.get('location')!r}")
    ok, what = body_equal(
        rec["body"], got["body"], rec["content_type"], strict, rec.get("at"), got.get("at")
    )
    if rec.get("error_page"):  # the runtime's error page: status and type count, not its text
        ok = True
    if rec.get("antiforgery") != got.get("antiforgery"):
        out.append(f"anti-forgery token: {got.get('antiforgery')!r}, "
                   f"recorded {rec.get('antiforgery')!r}")  # fmt: skip
    if not ok:
        out.append(f"{what} differs: got {got['body'][:300]!r}, recorded {rec['body'][:300]!r}")
    for key, what in (
        ("session_after", "session after the request"),
        ("outbound", "calls to other services"),
        ("mail", "mail sent"),
    ):
        if key not in rec:
            continue
        keep = key != "outbound" or _has_scheme(rec.get(key))
        if norm_json(_side(key, rec.get(key), keep)) != norm_json(_side(key, got.get(key), keep)):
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


def _is_db(problem: str) -> bool:
    return problem.startswith("database") or ": database changes differ" in problem


def compare_all(
    recorded: list[dict[str, Any]], replayed: list[dict[str, Any]], strict: bool = False
) -> dict[str, Any]:
    by_id = {r["id"]: r for r in replayed}
    cases = []
    for rec in recorded:
        got = by_id.get(rec["id"])
        problems = ["no response"] if got is None else compare_case(rec, got, strict)
        response_ok = got is not None and not any(not _is_db(p) for p in problems)
        db_ok = got is not None and not any(_is_db(p) for p in problems)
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
        # cases the legacy runtime answered with its own error page: body not compared
        "error_pages": [r["id"] for r in recorded if r.get("error_page")],
    }
