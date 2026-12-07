"""Time-dependent SQL (NOW(), CURDATE(), GETDATE(), ...) handled explicitly.

A report whose SQL reads the clock returns different results at different times with no
data change. Every ladder step therefore computes at a pinned as-of instant:

- MySQL / MariaDB: `SET timestamp = <as_of>` pins NOW(), CURDATE(), CURRENT_TIMESTAMP,
  UTC_TIMESTAMP() and UNIX_TIMESTAMP() for the session. SYSDATE() ignores it (unless the
  server runs with --sysdate-is-now), so SQL using SYSDATE() cannot be pinned.
- SQL Server: GETDATE() / SYSDATETIME() cannot be pinned per session: the SQL needs an
  @as_of parameter first (a reviewed rewrite), so serving steps are blocked until then.

Cache keys and blob names include the as-of instant, the payload carries it (the screen can
show "as of ..."), and parity is checked against the legacy SQL run at the same instant.
Whether results really drift is measured on the sandbox (the same probe at as-of + 1 day
and + 31 days), not assumed."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

# function -> pinnable with MySQL/MariaDB `SET timestamp`
_FUNCS: dict[str, bool] = {
    "NOW": True,
    "CURDATE": True,
    "CURRENT_DATE": True,
    "CURRENT_TIME": True,
    "CURRENT_TIMESTAMP": True,
    "CURTIME": True,
    "LOCALTIME": True,
    "LOCALTIMESTAMP": True,
    "UTC_DATE": True,
    "UTC_TIME": True,
    "UTC_TIMESTAMP": True,
    "UNIX_TIMESTAMP": True,  # only without arguments, see below
    "SYSDATE": False,
    "GETDATE": False,
    "GETUTCDATE": False,
    "SYSDATETIME": False,
    "SYSUTCDATETIME": False,
    "SYSDATETIMEOFFSET": False,
}
_CALL = re.compile(r"\b(" + "|".join(_FUNCS) + r")\b\s*(\(\s*\))?", re.I)
_NEEDS_PARENS = {
    "NOW",
    "CURDATE",
    "CURTIME",
    "SYSDATE",
    "UTC_DATE",
    "UTC_TIME",
    "UTC_TIMESTAMP",
    "UNIX_TIMESTAMP",
    "GETDATE",
    "GETUTCDATE",
    "SYSDATETIME",
    "SYSUTCDATETIME",
    "SYSDATETIMEOFFSET",
}
_COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)


@dataclass
class ClockUse:
    object: str
    path: str
    line: int
    function: str
    pinnable: bool

    @property
    def handling(self) -> str:
        if self.pinnable:
            return "pinned per session with SET timestamp = as_of; as_of in key and payload"
        return (
            "cannot be pinned per session: rewrite to an @as_of parameter first (person "
            "reviews); cache and pre-generation stay blocked for this report"
        )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"handling": self.handling}


def _blank_comments(sql: str) -> str:
    return _COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), sql)


def clock_uses(name: str, path: str, sql: str) -> list[ClockUse]:
    """Clock reads in one SQL object, with their line numbers (comments ignored)."""
    code = _blank_comments(sql)
    out = []
    for m in _CALL.finditer(code):
        fn = m.group(1).upper()
        if fn in _NEEDS_PARENS and not m.group(2):
            # an identifier, or UNIX_TIMESTAMP(<arg>) converting a value: not a clock read
            continue
        out.append(ClockUse(name, path, code.count("\n", 0, m.start()) + 1, fn, _FUNCS[fn]))
    return out


def summarize(uses: list[ClockUse], drift: dict[str, Any] | None) -> dict[str, Any]:
    """Findings + measured drift -> what the serving steps must do."""
    changed = sorted(
        pid
        for pid, d in (drift or {}).items()
        if any(d.get(k) for k in ("plus_1_day", "plus_31_days"))
    )
    pinnable = all(u.pinnable for u in uses)
    return {
        "uses": [u.as_dict() for u in uses],
        "time_dependent": bool(uses),
        "pinnable": pinnable,
        "drift_measured": drift is not None,
        "drift": drift or {},
        "probes_that_drift": changed,
        "closed_periods_immutable": None if drift is None else not changed,
        "rule": (
            "no clock reads: results change only with data"
            if not uses
            else "results change with the clock: every served result is computed at a pinned "
            "as-of instant (start of the policy's staleness bucket), carries that as_of, and is "
            "keyed by it; blobs expire with their bucket"
            + ("" if pinnable else "; NOT pinnable: serving steps blocked until rewritten")
        ),
    }
