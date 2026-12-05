"""Secret redaction applied to every string before it reaches any model (Section 25 #56)."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),  # noqa: E501
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{16,}")),
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),  # noqa: E501
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
]  # fmt: skip

# Keep the match group(1), replace group(3) (the secret value).
_ASSIGNMENT = re.compile(
    r"""((?:['"]?)(?:password|passwd|pwd|pass|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret)(?:['"]?)\s*(?:=>|=|:)\s*)(['"])([^'"\n]{3,})\2""",
    re.IGNORECASE,
)
_DSN = re.compile(r"\b([a-z][a-z0-9+.-]*://[^:/\s@]+:)([^@\s/]+)(@)", re.IGNORECASE)
# 3rd positional string literal of DB connect calls is a password: mysql_connect(h, u, 'pw')
_CONNECT = re.compile(
    r"""((?:mysql_connect|mysqli_connect|mysql_pconnect|new\s+mysqli|new\s+PDO|sqlsrv_connect|pg_connect)\s*\(\s*[^,()]+,\s*[^,()]+,\s*)(['"])([^'"\n]+)\2""",
    re.IGNORECASE,
)
_DEFINE = re.compile(
    r"""(define\s*\(\s*['"]\w*(?:PASS|PWD|SECRET|KEY|TOKEN)\w*['"]\s*,\s*)(['"])([^'"\n]{3,})\2""",
    re.IGNORECASE,
)
# .NET / ODBC connection strings: Password=...; Pwd=... (value up to ; or a quote)
_CONNSTR = re.compile(r"""(\b(?:password|pwd)\s*=\s*)([^;"'<>\s][^;"'<>]*)""", re.IGNORECASE)
_TOKEN = re.compile(r"[A-Za-z0-9+/_\-=]{32,}")


@dataclass
class RedactionResult:
    text: str
    count: int = 0
    kinds: Counter[str] = field(default_factory=Counter)


def _entropy(s: str) -> float:
    counts = Counter(s)
    return -sum(c / len(s) * math.log2(c / len(s)) for c in counts.values())


def _looks_random(token: str) -> bool:
    classes = sum(bool(re.search(p, token)) for p in (r"[a-z]", r"[A-Z]", r"[0-9]"))
    is_hex_digest = re.fullmatch(r"[0-9a-f]{32,64}", token) is not None
    return classes >= 3 and _entropy(token) > 4.2 and not is_hex_digest


def redact(text: str) -> RedactionResult:
    result = RedactionResult(text=text)

    def sub(kind: str, pattern: re.Pattern[str], repl: str) -> None:
        new, n = pattern.subn(repl, result.text)
        if n:
            result.text = new
            result.count += n
            result.kinds[kind] += n

    for kind, pattern in _PATTERNS:
        sub(kind, pattern, f"[REDACTED:{kind}]")
    sub("assignment", _ASSIGNMENT, r"\1\2[REDACTED:secret]\2")
    sub("define", _DEFINE, r"\1\2[REDACTED:secret]\2")
    sub("db_connect", _CONNECT, r"\1\2[REDACTED:secret]\2")
    sub("dsn_password", _DSN, r"\1[REDACTED:secret]\3")
    sub("connstr_password", _CONNSTR, r"\1[REDACTED:secret]")

    def high_entropy(m: re.Match[str]) -> str:
        if _looks_random(m.group(0)):
            result.count += 1
            result.kinds["high_entropy"] += 1
            return "[REDACTED:high_entropy]"
        return m.group(0)

    result.text = _TOKEN.sub(high_entropy, result.text)
    return result


def redact_obj(obj: Any) -> tuple[Any, int]:
    """Redact every string inside a JSON-like structure; returns (copy, redaction count)."""
    if isinstance(obj, str):
        r = redact(obj)
        return r.text, r.count
    if isinstance(obj, dict):
        total, out = 0, {}
        for k, v in obj.items():
            out[k], n = redact_obj(v)
            total += n
        return out, total
    if isinstance(obj, list):
        total, items = 0, []
        for v in obj:
            item, n = redact_obj(v)
            items.append(item)
            total += n
        return items, total
    return obj, 0
