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

import difflib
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


# ASP.NET's error page, or IIS's own (a request ASP.NET never answered)
_ASPNET_ERROR = re.compile(
    r"Server Error in '[^']*' Application\.|<title>IIS [\d.]+ Detailed Error - "
)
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


def html_lines(body: str, path: str) -> list[str]:
    """An HTML page as one line per element and text run (lma.uiport.structure): attribute
    order, whitespace between tags and comments do not count, class names are a set, and
    the anti-forgery token's value and place in its form are not compared (the form must
    still carry one). Text is normalised as everywhere else here: timestamps only."""
    from lma.uiport.structure import lines

    return lines(body, path, norm_text)


def html_diff(a: str, b: str, path: str, limit: int = 3) -> list[str]:
    """Differences between two pages, as `- recorded` / `+ got` lines (the first few)."""
    la, lb = html_lines(a, path), html_lines(b, path)
    if la == lb:
        return []
    out = [d for d in difflib.ndiff(la, lb) if d[:1] in "+-"]
    return [d[:300] for d in out[: limit * 2]] or ["(order differs)"]


def body_equal(
    a: str,
    b: str,
    kind: str,
    strict: bool = False,
    at_a: float | None = None,
    at_b: float | None = None,
    path: str = "",
) -> tuple[bool, str]:
    if kind == "text/html" and norm_text(a) != norm_text(b):
        diff = html_diff(a, b, path)
        return not diff, "HTML page (" + " | ".join(diff) + ")" if diff else "HTML page"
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


APP = "http://{app}"


# .NET's default DateTime text (en-US): 12/10/2026 7:31:13 AM
_NET_TS = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4}) (\d{1,2}):(\d{2}):(\d{2}) ([AP]M)\b")
CLOCK_WINDOW_S = 86400.0  # the server's time zone is not known: within a day of the request


def mask_clock(body: str, at: float | None) -> str:
    """A date-time in .NET's default format that lies within a day of the request is the
    clock (a session start, "generated at"): replaced by <ts>. Any other date-time - a
    stored one - is compared as written."""
    if at is None:
        return body

    def one(m: re.Match[str]) -> str:
        mo, d, y, h, mi, s = (int(x) for x in m.groups()[:6])
        h = h % 12 + (12 if m.group(7) == "PM" else 0)
        try:
            when = datetime(y, mo, d, h, mi, s, tzinfo=UTC).timestamp()
        except ValueError:
            return m.group(0)
        return "<ts>" if abs(when - at) <= CLOCK_WINDOW_S else m.group(0)

    return _NET_TS.sub(one, body)


def _own_address(r: dict[str, Any]) -> dict[str, Any]:
    """The address the app was called on, wherever it wrote it into the body or the
    Location header, replaced by one placeholder: a page that links to itself by full
    address differs only by the port the harness happened to use. The clock in .NET's
    default format goes the same way (mask_clock)."""
    base = r.get("base")
    if not base:
        return r
    body, location = r.get("body") or "", r.get("location") or ""
    for own in [base, *(r.get("base_also") or [])]:
        body, location = body.replace(own, APP), location.replace(own, APP)
    return {**r, "body": mask_clock(body, r.get("at")), "location": location or None}


def compare_case(rec: dict[str, Any], got: dict[str, Any], strict: bool = False) -> list[str]:
    out = []
    if rec.get("base") and got.get("base"):  # only its own address, and only on both sides
        rec, got = _own_address(rec), _own_address(got)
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
        rec["body"],
        got["body"],
        rec["content_type"],
        strict,
        rec.get("at"),
        got.get("at"),
        str(rec.get("path") or ""),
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


def mark_unstable(
    results: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    earlier: dict[str, Any] | None,
    strict: bool = False,
) -> list[str]:
    """Cases the legacy app itself answers differently from one recording to the next
    (e.g. which of two failing validation rules is reported first is not defined in .NET).
    They carry `unstable` (the difference) and are not compared with the migrated app: there
    is no single recorded behaviour to hold it to. `earlier` is the previous recording of
    the endpoint; only cases sent unchanged count, and a mark stays once made."""
    if not earlier:
        return []
    sent = {c["id"]: c for c in earlier.get("cases") or []}
    before = {r["id"]: r for r in earlier.get("results") or []}
    now = {c["id"]: json.loads(json.dumps(c, default=str)) for c in cases}
    out = []
    for r in results:
        old = before.get(r["id"])
        # recordings made before the app's own address was kept are not comparable
        same = old is not None and sent.get(r["id"]) == now.get(r["id"])
        if old is None or not same or not (old.get("base") and r.get("base")):
            continue
        diff = old.get("unstable") or compare_case(old, r, strict)
        if diff:
            r["unstable"] = [str(d)[:400] for d in diff][:3]
            out.append(r["id"])
    return out


def compare_all(
    recorded: list[dict[str, Any]], replayed: list[dict[str, Any]], strict: bool = False
) -> dict[str, Any]:
    by_id = {r["id"]: r for r in replayed}
    cases = []
    unstable = [r["id"] for r in recorded if r.get("unstable")]
    recorded = [r for r in recorded if not r.get("unstable")]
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
        # cases the legacy app answered differently in two recordings: not compared
        "unstable": unstable,
    }
