"""UI parity (ladder rung 6): compare what a browser shows on the legacy page with what it
shows on the migrated page, case by case, on the same seeded data.

Inputs are the browser captures written by the Playwright driver (lma/frontend/driver.mjs):
visible text, forms and fields, links, the requests and dialogs a scripted interaction
caused, and a screenshot diff ratio computed in the same container. All deterministic.

Normalised before comparing (CLAUDE.md layer 7): timestamps, 32+ hex ids, session-id
parameters (osCsid, PHPSESSID, ...) in links, form fields and submitted data, the local
origin (legacy and migrated apps run on different ports), whitespace and &nbsp;.
Nothing else is forgiven: text order, field names / types / required flags, hidden
values, select options, link targets, submitted fields and dialog messages must match.
"""

from __future__ import annotations

import difflib
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

SESSION_PARAMS = frozenset(
    {"oscsid", "phpsessid", "sid", "sessionid", "session_id", "jsessionid", "aspsessionid"}
)
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
DEFAULT_SHOT_THRESHOLD = 0.01  # share of pixels that may differ (pixelmatch threshold 0.1)

_TS = re.compile(
    r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?"
    # .NET's default en-US DateTime.ToString(): 12/8/2026 10:43:07 AM
    r"|\b\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}(?::\d{2})?(?:\s?[AP]M)?"
)
# Hidden fields whose value is generated per response: compared by presence, not by value.
GENERATED_FIELDS = frozenset({"__requestverificationtoken"})
MACHINE = "<machine>"
_HEX = re.compile(r"\b[0-9a-f]{32,}\b", re.I)
_WS = re.compile(r"\s+")
CHECKS = ("text", "forms", "links", "interactions", "screenshot")


def norm_text(s: str) -> str:
    s = s.replace("\xa0", " ")
    return _WS.sub(" ", _HEX.sub("<id>", _TS.sub("<ts>", s))).strip()


def mask_machine(obj: Any, names: list[str]) -> Any:
    """A copy of a capture with each side's own machine name replaced by one placeholder.
    Only the exact names given (read from the two machines) are masked, nothing else."""
    pats = [re.compile(re.escape(n), re.I) for n in names if len(n) >= 4]
    if not pats:
        return obj

    def walk(o: Any) -> Any:
        if isinstance(o, str):
            for p in pats:
                o = p.sub(MACHINE, o)
            return o
        if isinstance(o, list):
            return [walk(x) for x in o]
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()}
        return o

    return walk(obj)


def norm_lines(text: str | list[str]) -> list[str]:
    lines = text.splitlines() if isinstance(text, str) else text
    return [x for x in (norm_text(ln) for ln in lines) if x]


def _drop_session(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(k, norm_text(v)) for k, v in pairs if k.lower() not in SESSION_PARAMS]


def norm_url(url: str | None) -> str:
    """Local origin stripped, session parameters dropped, the rest kept in order."""
    if not url:
        return ""
    u = urlsplit(url.strip())
    q = urlencode(_drop_session(parse_qsl(u.query, keep_blank_values=True)))
    local = (u.hostname or "") in LOCAL_HOSTS or not u.netloc
    base = (u.path or "/") if local else f"{u.scheme}://{u.netloc}{u.path or '/'}"
    out = base + (f"?{q}" if q else "")
    return out + (f"#{u.fragment}" if u.fragment else "")


def norm_field(f: dict[str, Any]) -> dict[str, Any] | None:
    name = str(f.get("name") or "")
    if name.lower() in SESSION_PARAMS:
        return None
    tag = str(f.get("tag") or "input").lower()
    typ = str(f.get("type") or ("text" if tag == "input" else tag)).lower()
    out: dict[str, Any] = {
        "tag": tag,
        "type": typ,
        "name": name,
        "required": bool(f.get("required")),
    }
    if typ in ("hidden", "submit", "checkbox", "radio") and f.get("value") is not None:
        generated = name.lower() in GENERATED_FIELDS
        out["value"] = "<generated>" if generated else norm_text(str(f["value"]))
    if f.get("options") is not None:
        out["options"] = [
            (norm_text(str(o.get("value", ""))), norm_text(str(o.get("label", ""))))
            for o in f["options"]
        ]
    return out


def norm_form(f: dict[str, Any]) -> dict[str, Any]:
    fields = [x for x in (norm_field(fl) for fl in f.get("fields", [])) if x is not None]
    # a generated token is compared by presence only: MVC 5 renders it where the view
    # calls AntiForgeryToken(), ASP.NET Core at the end of the form (measured on eShop).
    # Every other field keeps its position.
    fields.sort(key=lambda x: x["name"].lower() not in GENERATED_FIELDS)
    return {
        "name": f.get("name") or "",
        "action": norm_url(f.get("action")),
        "method": str(f.get("method") or "get").lower(),
        "fields": fields,
    }


def norm_links(links: list[dict[str, Any]]) -> Counter[tuple[str, str]]:
    return Counter((norm_url(x.get("href")), norm_text(str(x.get("text") or ""))) for x in links)


def parse_body(body: str, content_type: str) -> list[tuple[str, str]]:
    """Submitted fields from a captured request body (urlencoded, multipart or JSON)."""
    ct = (content_type or "").lower()
    if "multipart/form-data" in ct:
        m = re.search(r"boundary=([^;]+)", content_type, re.I)
        if not m:
            return []
        out = []
        for part in body.split("--" + m.group(1).strip('"')):
            nm = re.search(r'name="([^"]*)"', part)
            if nm and "\r\n\r\n" in part:
                out.append((nm.group(1), part.split("\r\n\r\n", 1)[1].rstrip("\r\n")))
        return out
    if "json" in ct:
        import json

        try:
            data = json.loads(body or "null")
        except ValueError:
            return [("<body>", body)]
        if isinstance(data, dict):
            return [(str(k), str(v)) for k, v in data.items()]
        return [("<body>", str(data))]
    return parse_qsl(body or "", keep_blank_values=True)


def norm_request(r: dict[str, Any]) -> dict[str, Any]:
    fields = _drop_session(parse_body(str(r.get("body") or ""), str(r.get("content_type") or "")))
    return {
        "method": str(r.get("method") or "GET").upper(),
        "url": norm_url(r.get("url")),
        "fields": sorted(fields),
    }


def _diff(a: list[str], b: list[str], n: int = 12) -> str:
    d = [
        x
        for x in difflib.unified_diff(a, b, "legacy", "migrated", lineterm="", n=0)
        if not x.startswith(("---", "+++", "@@"))
    ]
    return "; ".join(d[:n]) + (f"; ... {len(d) - n} more" if len(d) > n else "")


@dataclass
class CaseParity:
    id: str
    hidden: bool
    checks: dict[str, bool]
    problems: list[str]
    shot_ratio: float | None

    @property
    def ok(self) -> bool:
        return all(self.checks.values())


def compare_capture(
    legacy: dict[str, Any],
    migrated: dict[str, Any] | None,
    *,
    shot_threshold: float = DEFAULT_SHOT_THRESHOLD,
    hidden: bool = False,
) -> CaseParity:
    cid = str(legacy.get("id"))
    if migrated is None or migrated.get("error"):
        why = "no capture" if migrated is None else f"page did not load: {migrated['error']}"
        return CaseParity(cid, hidden, dict.fromkeys(CHECKS, False), [why], None)
    checks: dict[str, bool] = {}
    problems: list[str] = []

    a, b = norm_lines(legacy.get("text", [])), norm_lines(migrated.get("text", []))
    checks["text"] = a == b
    if a != b:
        problems.append(f"visible text differs: {_diff(a, b)}")

    fa = [norm_form(f) for f in legacy.get("forms", [])]
    fb = [norm_form(f) for f in migrated.get("forms", [])]
    checks["forms"] = fa == fb
    if fa != fb:
        if len(fa) != len(fb):
            problems.append(f"{len(fb)} form(s), legacy has {len(fa)}")
        for i, (x, y) in enumerate(zip(fa, fb, strict=False)):
            for k in ("name", "action", "method"):
                if x[k] != y[k]:
                    problems.append(f"form {i} {k} {y[k]!r} != legacy {x[k]!r}")
            if x["fields"] != y["fields"]:
                problems.append(
                    f"form {i} ({x['name'] or x['action']}) fields differ: "
                    f"legacy {x['fields']}, migrated {y['fields']}"[:600]
                )

    la, lb = norm_links(legacy.get("links", [])), norm_links(migrated.get("links", []))
    checks["links"] = la == lb
    if la != lb:
        missing = list((la - lb).elements())[:6]
        extra = list((lb - la).elements())[:6]
        problems.append(f"links differ: missing {missing}, extra {extra}")

    ia, ib = legacy.get("interaction"), migrated.get("interaction")
    if ia is None:
        checks["interactions"] = True
    else:
        ok = ib is not None
        if ib is None:
            problems.append("interaction not run on the migrated page")
        else:
            ra = [norm_request(r) for r in ia.get("requests", [])]
            rb = [norm_request(r) for r in ib.get("requests", [])]
            if ra != rb:
                ok = False
                problems.append(f"submitted requests differ: legacy {ra}, migrated {rb}"[:600])
            da = [norm_text(x) for x in ia.get("dialogs", [])]
            db = [norm_text(x) for x in ib.get("dialogs", [])]
            if da != db:
                ok = False
                problems.append(f"dialogs differ: legacy {da}, migrated {db}")
            sa = [s["n"] for s in ia.get("steps", []) if s.get("ok")]
            sb = [s["n"] for s in ib.get("steps", []) if s.get("ok")]
            if sa != sb:
                ok = False
                errs = [s.get("error") for s in ib.get("steps", []) if not s.get("ok")]
                problems.append(f"interaction steps ok legacy {sa}, migrated {sb}: {errs[:2]}")
            ta, tb = norm_lines(ia.get("text", [])), norm_lines(ib.get("text", []))
            if ta != tb:
                ok = False
                problems.append(f"text after the interaction differs: {_diff(ta, tb, 6)}")
        checks["interactions"] = ok

    shot = migrated.get("shot_diff")
    ratio: float | None = None
    if not shot or shot.get("ratio") is None:
        checks["screenshot"] = False
        problems.append("no screenshot diff")
    else:
        ratio = float(shot["ratio"])
        checks["screenshot"] = ratio <= shot_threshold
        if ratio > shot_threshold:
            problems.append(
                f"screenshot differs in {ratio:.2%} of pixels (threshold {shot_threshold:.2%}; "
                f"legacy {shot.get('size_legacy')}, migrated {shot.get('size_new')})"
            )
    return CaseParity(cid, hidden, checks, problems, ratio)


def compare_all(
    recorded: list[dict[str, Any]],
    replayed: list[dict[str, Any]],
    *,
    shot_threshold: float = DEFAULT_SHOT_THRESHOLD,
) -> dict[str, Any]:
    """recorded: legacy captures with `hidden` flags; replayed: migrated captures."""
    by_id = {r["id"]: r for r in replayed}
    cases = [
        compare_capture(
            r, by_id.get(r["id"]), shot_threshold=shot_threshold, hidden=bool(r.get("hidden"))
        )
        for r in recorded
    ]
    per_check = {c: sum(x.checks.get(c, False) for x in cases) for c in CHECKS}
    return {
        "cases": [
            {
                "id": c.id,
                "hidden": c.hidden,
                "ok": c.ok,
                "checks": c.checks,
                "problems": c.problems,
                "shot_ratio": c.shot_ratio,
            }
            for c in cases
        ],
        "total": len(cases),
        "passed": sum(c.ok for c in cases),
        "per_check": per_check,
        "shot_threshold": shot_threshold,
        "hidden_failed": [c.id for c in cases if c.hidden and not c.ok],
        "visible_failed": [c.id for c in cases if not c.hidden and not c.ok],
    }


def rung6_detail(rep: dict[str, Any]) -> str:
    n_hidden = sum(c["hidden"] for c in rep["cases"])
    pc = rep["per_check"]
    worst = max((c["shot_ratio"] or 0.0 for c in rep["cases"]), default=0.0)
    return (
        f"{rep['passed']}/{rep['total']} screens identical (incl. {n_hidden} hidden): "
        f"text {pc['text']}, forms {pc['forms']}, links {pc['links']}, "
        f"interactions {pc['interactions']}, screenshot {pc['screenshot']} "
        f"(worst {worst:.2%}, threshold {rep['shot_threshold']:.2%})"
    )
