"""Where an endpoint calls other services (Mode B), read from the code without running it.

Every outbound call site (curl_init, CURLOPT_URL, file_get_contents / fopen on a URL) has
its address expression evaluated with what the spec already reads: string literals,
constants defined from literals (`define` / `const`, also built from other constants),
variables assigned once from those, and a wrapper function's parameter when every call of
the wrapper passes a resolvable address. Anything else (getenv, request input, database
values, a variable assigned twice) is "built at runtime": the endpoint stays with a person.
Nothing is guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_DEFINE = re.compile(r"\bdefine\(\s*['\"](\w+)['\"]\s*,\s*(.+?)\)\s*;", re.S)
_CONST = re.compile(r"\bconst\s+(\w+)\s*=\s*(.+?);", re.S)
_ASSIGN = re.compile(r"(\$\w+)\s*=(?![=>])\s*(.+?);", re.S)
_SITE = re.compile(
    r"\b(curl_init|file_get_contents|fopen|get_headers)\s*\("
    r"|\bcurl_setopt\s*\(\s*\$\w+\s*,\s*CURLOPT_URL\s*,",
    re.I,
)
_FUNC = re.compile(r"\bfunction\s+(\w+)\s*\(([^)]*)\)\s*\{")
_BASE = re.compile(r"^(https?)://([A-Za-z0-9.\-]+)(?::(\d+))?(?:[/?#]|$)", re.I)
_SOCKET = re.compile(r"\b(fsockopen|stream_socket_client)\s*\(", re.I)
# TLS options the sandbox CA cannot stand in for
_CLIENT_CERT = re.compile(
    r"\bCURLOPT_(SSLCERT|SSLKEY|SSLCERTTYPE|SSLKEYPASSWD|KEYPASSWD)\b|['\"](local_cert|local_pk)['\"]",
    re.I,
)
_PINNED = re.compile(r"\bCURLOPT_PINNEDPUBLICKEY\b|['\"]peer_fingerprint['\"]", re.I)
_NO_VERIFY = re.compile(
    r"CURLOPT_SSL_VERIFY(?:PEER|HOST)\s*,\s*(?:false|0)\b"
    r"|['\"]verify_peer(?:_name)?['\"]\s*=>\s*false",
    re.I,
)
_OWN_CA = re.compile(r"\bCURLOPT_(CAINFO|CAPATH)\b|['\"](cafile|capath)['\"]\s*=>", re.I)
MAX_DEPTH = 8


@dataclass
class Resolved:
    """An address expression: the text it starts with, and what stopped the evaluation."""

    prefix: str
    blocker: str = ""  # "" = fully resolved

    @property
    def base(self) -> tuple[str, str, int] | None:
        """(scheme, host, port) when the scheme and the whole host are known."""
        m = _BASE.match(self.prefix)
        if not m:
            return None
        if self.blocker and len(m.group(0)) == len(self.prefix) and not self.prefix.endswith("/"):
            return None  # 'https://' . $host or 'https://api' . $suffix: host not known
        scheme = m.group(1).lower()
        port = int(m.group(3) or (443 if scheme == "https" else 80))
        return scheme, m.group(2).lower(), port


@dataclass
class Outbound:
    stubs: dict[tuple[str, str, int], list[str]] = field(default_factory=dict)  # base -> sites
    problems: list[str] = field(default_factory=list)
    sites: int = 0
    verifies_tls: bool = True  # False: the legacy code switches certificate checks off


def _strip_comments(code: str) -> str:
    out, i, n = [], 0, len(code)
    while i < n:
        c = code[i]
        if c in "'\"":
            j = _string_end(code, i)
            out.append(code[i:j])
            i = j
        elif code.startswith("//", i) or (c == "#" and not code.startswith("#[", i)):
            j = code.find("\n", i)
            i = n if j < 0 else j
        elif code.startswith("/*", i):
            j = code.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _string_end(s: str, i: int) -> int:
    q, j = s[i], i + 1
    while j < len(s):
        if s[j] == "\\":
            j += 2
            continue
        if s[j] == q:
            return j + 1
        j += 1
    return len(s)


def _split_top(expr: str, sep: str) -> list[str]:
    """Split on `sep` outside strings and brackets."""
    parts, depth, cur, i = [], 0, [], 0
    while i < len(expr):
        c = expr[i]
        if c in "'\"":
            j = _string_end(expr, i)
            cur.append(expr[i:j])
            i = j
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == sep and depth == 0 and not (sep == "." and _in_number(expr, i)):
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts]


def _in_number(s: str, i: int) -> bool:
    return 0 < i < len(s) - 1 and s[i - 1].isdigit() and s[i + 1].isdigit()


def _args(code: str, open_paren: int) -> tuple[str, int]:
    """Text between the parenthesis at `open_paren - 1` and its match."""
    depth, i = 1, open_paren
    while i < len(code) and depth:
        c = code[i]
        if c in "'\"":
            i = _string_end(code, i)
            continue
        depth += c == "("
        depth -= c == ")"
        i += 1
    return code[open_paren : i - 1], i


def _literal(tok: str) -> str | None:
    if len(tok) >= 2 and tok[0] == tok[-1] == "'":
        return tok[1:-1].replace("\\'", "'").replace("\\\\", "\\")
    if len(tok) >= 2 and tok[0] == tok[-1] == '"' and "$" not in tok and "{" not in tok:
        return tok[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return None


class Resolver:
    def __init__(self, code: str) -> None:
        self.code = _strip_comments(code)
        self.consts: dict[str, str] = {}
        for rx in (_DEFINE, _CONST):
            for m in rx.finditer(self.code):
                self.consts.setdefault(m.group(1), m.group(2).strip())
        self.assigns: dict[str, set[str]] = {}
        for m in _ASSIGN.finditer(self.code):
            self.assigns.setdefault(m.group(1), set()).add(m.group(2).strip())
        self.appended = set(re.findall(r"(\$\w+)\s*\.=", self.code))
        self.funcs: list[tuple[str, list[str], int, int]] = []  # name, params, start, end
        for m in _FUNC.finditer(self.code):
            params = [p.split("=")[0].strip().lstrip("&") for p in m.group(2).split(",")]
            body_start = m.end()
            _, end = self._block(body_start)
            self.funcs.append((m.group(1), [p for p in params if p], m.start(), end))

    def _block(self, start: int) -> tuple[str, int]:
        depth, i = 1, start
        while i < len(self.code) and depth:
            c = self.code[i]
            if c in "'\"":
                i = _string_end(self.code, i)
                continue
            depth += c == "{"
            depth -= c == "}"
            i += 1
        return self.code[start:i], i

    def resolve(self, expr: str, at: int = -1, depth: int = 0) -> Resolved:
        if depth > MAX_DEPTH:
            return Resolved("", "too many indirections")
        prefix = ""
        for tok in _split_top(expr, "."):
            tok = tok.strip()
            while tok.startswith("(") and tok.endswith(")"):
                tok = tok[1:-1].strip()
            lit = _literal(tok)
            if lit is not None:
                prefix += lit
                continue
            if re.fullmatch(r"[A-Za-z_]\w*", tok) and tok in self.consts:
                r = self.resolve(self.consts[tok], -1, depth + 1)
            elif re.fullmatch(r"\$\w+", tok):
                r = self._variable(tok, at, depth)
            else:
                r = Resolved("", tok)
            prefix += r.prefix
            if r.blocker:
                return Resolved(prefix, r.blocker)
        return Resolved(prefix)

    def _variable(self, var: str, at: int, depth: int) -> Resolved:
        values = self.assigns.get(var, set())
        if len(values) == 1:
            r = self.resolve(next(iter(values)), at, depth + 1)
            if var in self.appended and not r.blocker:
                return Resolved(r.prefix, f"{var} (appended to with .=)")
            return r
        if len(values) > 1:
            return Resolved("", f"{var} (assigned {len(values)} different ways)")
        fn = next((f for f in self.funcs if f[2] <= at < f[3] and var in f[1]), None)
        if fn is None:
            return Resolved("", var)
        # a wrapper's parameter: every call of the wrapper must pass the same known base
        name, params, _, _ = fn
        idx = params.index(var)
        found: list[Resolved] = []
        for m in re.finditer(rf"(?<![\w>$]){re.escape(name)}\s*\(", self.code):
            if self.code[max(0, m.start() - 9) : m.start()].rstrip().endswith("function"):
                continue
            args = _split_top(_args(self.code, m.end())[0], ",")
            if idx >= len(args) or not args[idx]:
                return Resolved("", f"{var} (a call of {name}() leaves it out)")
            found.append(self.resolve(args[idx], m.start(), depth + 1))
        if not found:
            return Resolved("", f"{var} (parameter of {name}(), never called here)")
        bases = {r.base for r in found}
        if None in bases or len(bases) != 1:
            why = next((r.blocker for r in found if r.base is None), "") or "different hosts"
            return Resolved("", f"{var} (parameter of {name}(): {why})")
        return found[0]


def _runtime_reason(r: Resolved) -> str:
    blocker = r.blocker
    if not blocker:
        return f"that is not an http(s) address ({r.prefix[:40]!r})"
    m = re.search(r"getenv\(\s*['\"](\w+)", blocker)
    if m:
        return f"read from the environment variable {m.group(1)} at runtime"
    if re.search(r"\$_(GET|POST|REQUEST|COOKIE|SERVER|SESSION)\b", blocker):
        return f"taken from the request ({blocker[:60]})"
    return f"built from {blocker[:80]}, which is not a constant the spec reads"


def find_outbound(code: str) -> Outbound:
    """Call sites and the services they reach. A call whose address is built at runtime,
    a raw socket, or TLS the sandbox CA cannot stand in for -> a problem (gated)."""
    res = Resolver(code)
    out = Outbound()
    for m in _SITE.finditer(res.code):
        fn = (m.group(1) or "CURLOPT_URL").lower()
        args, _ = _args(res.code, m.end())
        first = _split_top(args, ",")[0] if args.strip() else ""
        if fn == "curl_init" and not first:
            continue  # the address comes with CURLOPT_URL
        r = res.resolve(first, m.start())
        base = r.base
        is_url = base is not None or _BASE.match(r.prefix) or r.prefix.lower().startswith("http")
        if fn in ("file_get_contents", "fopen", "get_headers") and not is_url:
            continue  # a local file or php://input, not a call to another service
        out.sites += 1
        if base is None:
            out.problems.append(
                f"calls another service at an address {_runtime_reason(r)}: needs a person"
            )
            continue
        out.stubs.setdefault(base, []).append(f"{fn}({first[:60]})")
    if _SOCKET.search(res.code):
        out.sites += 1
        out.problems.append("opens a raw socket (fsockopen / stream_socket_client): needs a person")
    if out.sites:
        out.verifies_tls = not _NO_VERIFY.search(res.code)
        if _CLIENT_CERT.search(res.code):
            out.problems.append(
                "authenticates with a client certificate: the sandbox cannot stand in for it, "
                "needs a person"
            )
        if _PINNED.search(res.code):
            out.problems.append(
                "pins the server's certificate or key: a sandbox certificate cannot match, "
                "needs a person"
            )
        if _OWN_CA.search(res.code):
            out.problems.append(
                "sets its own CA bundle (CURLOPT_CAINFO / cafile): the sandbox CA is not in it, "
                "needs a person"
            )
    return out
