"""Small, deterministic readers for the C# that appears inside Razor views and helpers:
balanced argument lists, string literals, simple lambdas and anonymous objects.

They never guess: anything they cannot read exactly comes back as None, and the caller
keeps the original code (and records why).
"""

from __future__ import annotations

import re

_OPEN = {"(": ")", "{": "}", "[": "]"}
_CLOSE = {")", "}", "]"}
_IDENT = re.compile(r"^[A-Za-z_]\w*$")
_NAMED = re.compile(r"^\s*([A-Za-z_]\w*)\s*:(?!:)\s*(.+)$", re.S)
_LAMBDA = re.compile(
    r"^\s*\(?\s*([A-Za-z_]\w*)\s*\)?\s*=>\s*([A-Za-z_]\w*)((?:\.[A-Za-z_]\w*)+)\s*$"
)


def skip_string(text: str, i: int) -> int:
    """`text[i]` starts a C# string or char literal (or @"..", $"..", $@".."): the index
    after it. Interpolation holes are skipped by brace depth."""
    verbatim = interp = False
    j = i
    while j < len(text) and text[j] in "@$":
        verbatim |= text[j] == "@"
        interp |= text[j] == "$"
        j += 1
    if j >= len(text):
        return j
    q = text[j]
    j += 1
    depth = 0
    while j < len(text):
        c = text[j]
        if interp and c == "{":
            if j + 1 < len(text) and text[j + 1] == "{":
                j += 2
                continue
            depth += 1
        elif interp and c == "}" and depth:
            depth -= 1
        elif depth == 0:
            if c == "\\" and not verbatim:
                j += 2
                continue
            if c == q:
                if verbatim and j + 1 < len(text) and text[j + 1] == q:
                    j += 2
                    continue
                return j + 1
            if c == "\n" and not verbatim:
                return j  # unterminated: stop at the line end
        j += 1
    return j


def _starts_string(text: str, i: int) -> bool:
    c = text[i]
    if c in "\"'":
        return True
    return c in "@$" and i + 1 < len(text) and (text[i + 1] in '"$@') and '"' in text[i : i + 3]


def match_paren(text: str, open_at: int) -> int | None:
    """Index of the bracket closing `text[open_at]`, or None (unbalanced)."""
    stack = [_OPEN[text[open_at]]]
    j = open_at + 1
    while j < len(text):
        c = text[j]
        if _starts_string(text, j):
            j = skip_string(text, j)
            continue
        if c in _OPEN:
            stack.append(_OPEN[c])
        elif c in _CLOSE:
            if not stack or stack[-1] != c:
                return None
            stack.pop()
            if not stack:
                return j
        j += 1
    return None


def split_args(s: str) -> list[str]:
    """Top-level comma split of an argument list (no surrounding parentheses)."""
    out: list[str] = []
    depth = 0
    start = 0
    j = 0
    while j < len(s):
        c = s[j]
        if _starts_string(s, j):
            j = skip_string(s, j)
            continue
        if c in _OPEN:
            depth += 1
        elif c in _CLOSE:
            depth -= 1
        elif c == "," and depth == 0:
            out.append(s[start:j].strip())
            start = j + 1
        elif c == "<" and depth == 0:
            # generic type arguments (new List<int, string>) are rare in views: count them
            end = s.find(">", j)
            if end != -1 and re.fullmatch(r"<[\w\s,.<>]*", s[j:end]):
                j = end
        j += 1
    tail = s[start:].strip()
    if tail or out:
        out.append(tail)
    return out


def named(arg: str) -> tuple[str | None, str]:
    """`htmlAttributes: new {..}` -> ('htmlAttributes', 'new {..}'); positional -> (None, arg)."""
    m = _NAMED.match(arg)
    if m and not arg.lstrip().startswith(("new", '"', "@")):
        return m.group(1), m.group(2).strip()
    return None, arg.strip()


def string_lit(arg: str) -> str | None:
    """The value of a plain or verbatim C# string literal, else None (interpolated strings
    and concatenations are not literals)."""
    a = arg.strip()
    if a.startswith('@"') and a.endswith('"') and len(a) >= 3:
        body = a[2:-1]
        if re.search(r'(?<!")"(?!")', body.replace('""', "")):
            return None
        return body.replace('""', '"')
    if not (a.startswith('"') and a.endswith('"') and len(a) >= 2):
        return None
    if skip_string(a, 0) != len(a):
        return None
    body = a[1:-1]
    out = []
    i = 0
    esc = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "'": "'", "0": "\0"}
    while i < len(body):
        c = body[i]
        if c == "\\":
            if i + 1 >= len(body) or body[i + 1] not in esc:
                return None  # \u.... and friends: not worth guessing
            out.append(esc[body[i + 1]])
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def lambda_path(arg: str) -> str | None:
    """`model => model.Address.City` -> 'Address.City'. Lambdas whose body does not start
    at the parameter (`m => item.Name`) are not model expressions: None."""
    m = _LAMBDA.match(arg)
    if not m or m.group(1) != m.group(2):
        return None
    return m.group(3)[1:]


def anon_obj(arg: str) -> list[tuple[str, str]] | None:
    """`new { @class = "x", id = item.Id }` -> [('@class', '"x"'), ('id', 'item.Id')];
    `null` -> []. Anything else (a variable, a dictionary) -> None."""
    a = arg.strip()
    if a == "null":
        return []
    m = re.match(r"^new\s*\{", a)
    if not m:
        return None
    open_at = a.index("{")
    close = match_paren(a, open_at)
    if close is None or close != len(a) - 1:
        return None
    out: list[tuple[str, str]] = []
    for part in split_args(a[open_at + 1 : close]):
        if not part:
            continue
        k, sep, v = part.partition("=")
        key = k.strip()
        if not sep or not _IDENT.match(key.lstrip("@")) or v.startswith(("=", ">")):
            return None  # `new { item.Id }` (projection) or `==` / `=>`: not readable
        out.append((key, v.strip()))
    return out
