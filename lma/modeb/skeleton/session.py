"""Session store shared with the legacy PHP app during the strangler cut-over: PHP session
files (serialize_handler=php) in SESSION_DIR, keyed by the PHPSESSID cookie. Swap the
backend here if the client keeps PHP sessions elsewhere (Redis, memcached, database)."""

import os
import re
import secrets
from pathlib import Path
from typing import Any

from fastapi import Request, Response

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


def _sid(request: Request) -> str:
    """The session id of this request: one set earlier in this request wins."""
    state = getattr(request, "state", None)
    return str(getattr(state, "lma_sid", "") or request.cookies.get(COOKIE, ""))


def load(request: Request) -> dict[str, Any]:
    """$_SESSION for this request ({} when there is no session)."""
    f = _file(_sid(request))
    if f is None or not f.is_file():
        return {}
    b, out, i = f.read_bytes(), {}, 0
    while i < len(b):
        j = b.index(b"|", i)
        out[b[i:j].decode()], i = _value(b, j + 1)
    return out


def _new_id(request: Request, response: Response) -> str:
    sid = secrets.token_hex(13)  # 26 characters, like PHP's default ids
    request.state.lma_sid = sid
    response.set_cookie(COOKIE, sid, path="/")
    return sid


def save(request: Request, data: dict[str, Any], response: Response | None = None) -> None:
    """Write $_SESSION back (call it when the legacy code changes the session). Without a
    session cookie, `response` gets a new session id, as PHP's session_start does."""
    sid = _sid(request)
    if _file(sid) is None and response is not None:
        sid = _new_id(request, response)
    f = _file(sid)
    if f is not None:
        f.write_bytes(b"".join(k.encode() + b"|" + _ser(v) for k, v in data.items()))


def regenerate(request: Request, response: Response) -> None:
    """session_regenerate_id(true): the data moves to a new id, the old file is removed."""
    data, old = load(request), _file(_sid(request))
    _new_id(request, response)
    save(request, data)
    if old is not None and old.is_file():
        old.unlink()
