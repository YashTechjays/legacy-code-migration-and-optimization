"""Helpers for ports of ASP.NET Core code (B2): .NET decimal rounding, System.Text.Json
output (decimals with their scale, DateTime as .NET writes it) and ProblemDetails.
Checked against .NET 8 output by the migration platform's tests."""

import json
import re
import secrets
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Any

from fastapi.responses import Response

JSON = "application/json; charset=utf-8"
PROBLEM = "application/problem+json; charset=utf-8"
PROBLEM_TYPES = {
    400: ("https://tools.ietf.org/html/rfc9110#section-15.5.1", "Bad Request"),
    404: ("https://tools.ietf.org/html/rfc9110#section-15.5.5", "Not Found"),
    409: ("https://tools.ietf.org/html/rfc9110#section-15.5.10", "Conflict"),
    422: ("https://tools.ietf.org/html/rfc4918#section-11.2", "Unprocessable Entity"),
    500: (
        "https://tools.ietf.org/html/rfc9110#section-15.6.1",
        "An error occurred while processing your request.",
    ),
}


def math_round(d: Decimal, n: int = 0, away: bool = False) -> Decimal:
    """Math.Round(d, n[, MidpointRounding.AwayFromZero]): ToEven by default; never pads
    (Math.Round(2.0m, 2) is 2.0)."""
    exp = d.as_tuple().exponent
    if isinstance(exp, int) and -exp <= n:
        return d
    return d.quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP if away else ROUND_HALF_EVEN)


def dotnet_datetime(dt: datetime, utc_kind: bool = False) -> str:
    """DateTime as System.Text.Json writes it: ISO 8601, fraction without trailing zeros,
    'Z' for DateTimeKind.Utc (utc_kind=True), no offset for values read from the database."""
    s = dt.strftime("%Y-%m-%dT%H:%M:%S")
    frac = f"{dt.microsecond:06d}".rstrip("0")
    if frac:
        s += "." + frac
    return s + ("Z" if utc_kind else "")


_NUM = re.compile(r'"\\u0000N(-?[0-9.]+)\\u0000"')


def _prep(v: Any) -> Any:
    if isinstance(v, Decimal):
        return "\x00N" + format(v, "f") + "\x00"  # written as a bare number by dumps()
    if isinstance(v, datetime):
        return dotnet_datetime(v)
    if isinstance(v, date):
        return v.isoformat() + "T00:00:00"
    if isinstance(v, dict):
        return {k: _prep(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_prep(x) for x in v]
    return v


def dumps(v: Any) -> str:
    """Compact JSON like System.Text.Json: Decimal keeps its scale, datetime as .NET writes it."""
    text = json.JSONEncoder(separators=(",", ":"), ensure_ascii=False).encode(_prep(v))
    return _NUM.sub(lambda m: m.group(1), text)


def json_response(v: Any, status: int = 200, headers: dict[str, str] | None = None) -> Response:
    return Response(dumps(v), status_code=status, media_type=JSON, headers=headers)


def trace_id() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-00"


def problem(
    status: int,
    title: str | None = None,
    errors: dict[str, list[str]] | None = None,
    type_: str | None = None,
) -> Response:
    """ProblemDetails as [ApiController] writes it (400 validation: title 'One or more
    validation errors occurred.' plus `errors`)."""
    t, default_title = PROBLEM_TYPES.get(status, ("about:blank", ""))
    body: dict[str, Any] = {"type": type_ or t, "title": title or default_title, "status": status}
    if errors is not None:
        body["errors"] = errors
    body["traceId"] = trace_id()
    return Response(dumps(body), status_code=status, media_type=PROBLEM)
