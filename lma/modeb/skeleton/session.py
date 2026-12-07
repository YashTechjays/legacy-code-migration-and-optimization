"""Session store shared with the legacy PHP app during the strangler cut-over: PHP session
files (serialize_handler=php) in SESSION_DIR, keyed by the PHPSESSID cookie. Swap the
backend here if the client keeps PHP sessions elsewhere (Redis, memcached, database)."""

import os
import re
from pathlib import Path
from typing import Any

from fastapi import Request

COOKIE = "PHPSESSID"
_SID = re.compile(r"^[A-Za-z0-9,-]{1,128}$")


def _file(sid: str) -> Path | None:
    if not _SID.match(sid):
        return None  # never build a path from an unchecked cookie
    return Path(os.environ.get("SESSION_DIR", "sessions")) / f"sess_{sid}"


def _value(b: bytes, i: int) -> tuple[Any, int]:
    t = b[i : i + 1]
    if t == b"N":
        return None, i + 2
    if t in (b"i", b"d", b"b"):
        j = b.index(b";", i)
        raw = b[i + 2 : j].decode()
        return (int(raw) if t == b"i" else float(raw) if t == b"d" else raw == "1"), j + 1
    if t == b"s":
        j = b.index(b":", i + 2)
        n = int(b[i + 2 : j])
        return b[j + 2 : j + 2 + n].decode("utf-8", "replace"), j + 2 + n + 2
    if t == b"a":
        j = b.index(b":", i + 2)
        n, k, out = int(b[i + 2 : j]), j + 2, {}
        for _ in range(n):
            key, k = _value(b, k)
            out[key], k = _value(b, k)
        return out, k + 1
    raise ValueError("unsupported session value")


def _ser(v: Any) -> bytes:
    if v is None:
        return b"N;"
    if isinstance(v, bool):
        return b"b:%d;" % v
    if isinstance(v, int):
        return b"i:%d;" % v
    if isinstance(v, float):
        return b"d:" + repr(v).encode() + b";"
    if isinstance(v, dict):
        items = b"".join(_ser(k) + _ser(x) for k, x in v.items())
        return b"a:%d:{" % len(v) + items + b"}"
    raw = str(v).encode()
    return b's:%d:"' % len(raw) + raw + b'";'


def load(request: Request) -> dict[str, Any]:
    """$_SESSION for this request ({} when there is no session)."""
    f = _file(request.cookies.get(COOKIE, ""))
    if f is None or not f.is_file():
        return {}
    b, out, i = f.read_bytes(), {}, 0
    while i < len(b):
        j = b.index(b"|", i)
        out[b[i:j].decode()], i = _value(b, j + 1)
    return out


def save(request: Request, data: dict[str, Any]) -> None:
    """Write $_SESSION back (call it when the legacy code changes the session)."""
    f = _file(request.cookies.get(COOKIE, ""))
    if f is not None:
        f.write_bytes(b"".join(k.encode() + b"|" + _ser(v) for k, v in data.items()))
