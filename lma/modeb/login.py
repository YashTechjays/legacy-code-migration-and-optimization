"""Login flows for Mode B: which endpoint logs a user in, with which synthetic credentials,
and the request sequences that exercise it (log in, then call the endpoint).

All deterministic, from the specs (session keys read and written, POST inputs, tables
read) and the schema:
  - a login endpoint takes a password-like POST input, writes a session key, reads a
    table with a password-like column the code names, and hashes the password in a way
    the seed can reproduce: md5, sha1, sha256 or a plain compare, each also with one salt
    put before or after the password (a string literal, a constant, or a column of the
    same row), and password_verify (bcrypt, written with a fixed synthetic salt). Other
    schemes are not guessed: the endpoint keeps its plain cases and a note says why.
  - the synthetic database gets credentials for that table (never client data): row i
    has the seeded user name and the password `lma-pass-<i>`, stored as the code hashes it.
  - an endpoint that reads a session key exactly one login endpoint writes gets sequence
    cases sharing one cookie jar: a good login, another user, a wrong password, an
    unknown user; each step is recorded and compared.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from lma.modeb.spec import Case, EndpointSpec

_PASS = re.compile(r"pass(word|wd)?|pwd", re.I)
_USER = re.compile(r"user|login|email|name|account", re.I)
PASSWORD = "lma-pass-{i}"  # noqa: S105 - synthetic password of seeded row i
WRONG = "wrong-pass"
LOGIN_USERS = 2  # seeded rows the login cases use

BCRYPT_SALT = b"$2b$04$lmaSyntheticSeedSaltu."  # fixed: the seed is the same every run


def _bcrypt(s: str) -> str:
    import bcrypt  # only needed for password_verify logins

    return "$2y$" + bcrypt.hashpw(s.encode(), BCRYPT_SALT).decode()[4:]  # PHP writes $2y$


HASHES: dict[str, Callable[[str], str]] = {
    "md5": lambda s: hashlib.md5(s.encode()).hexdigest(),  # noqa: S324 - legacy scheme
    "sha1": lambda s: hashlib.sha1(s.encode()).hexdigest(),  # noqa: S324 - legacy scheme
    "sha256": lambda s: hashlib.sha256(s.encode()).hexdigest(),
    "plain": lambda s: s,
    "bcrypt": _bcrypt,
}


def text_value(column: str, i: int) -> str:
    """The synthetic text value of row i (the seed's rule for text columns)."""
    low = column.lower()
    if "status" in low:
        return ["open", "paid", "pending"][(i - 1) % 3]
    if "email" in low:
        return f"user{i}@example.test"
    return f"{low}-{i}"


def password_hash(cred: dict[str, Any], i: int) -> str:
    """What the credential column of seeded row i holds for the password `lma-pass-<i>`."""
    pw, salt = PASSWORD.format(i=i), cred.get("salt")
    if salt:
        text = salt["text"] if "text" in salt else text_value(salt["col"], i)
        pw = text + pw if salt["side"] == "before" else pw + text
    return HASHES[cred["hash"]](pw)


def login_scheme(cred: dict[str, Any]) -> str:
    """`md5`, `sha1, salt column salt before the password`, ... for notes and reports."""
    salt = cred.get("salt")
    if not salt:
        return str(cred["hash"])
    what = "a fixed salt" if "text" in salt else f"salt column {salt['col']}"
    return f"{cred['hash']}, {what} {salt['side']} the password"


_LITERAL = r"'([^'\\$]*)'|\"([^\"\\$]*)\""
_SALT = (r"(?P<lit>'(?P<sq>[^'\\$]*)'|\"(?P<dq>[^\"\\$]*)\")|(?P<const>\b[A-Z_][A-Z0-9_]*\b)"
         r"|\$\w+(?:\[\s*['\"](?P<col>\w+)['\"]\s*\]|->(?P<prop>\w+))|(?P<var>\$\w+)")  # fmt: skip


def _salt(m: re.Match[str], code: str, side: str) -> tuple[dict[str, str] | None, str]:
    """The salt operand of a concatenation: literal text, a constant or variable set to
    one literal, or a column of the fetched row."""
    if m.group("lit") is not None:
        return {"text": m.group("sq") or m.group("dq") or "", "side": side}, ""
    if m.group("col") or m.group("prop"):
        return {"col": m.group("col") or m.group("prop"), "side": side}, ""
    name = m.group("const") or m.group("var")
    if m.group("const"):
        rx = (rf"define\(\s*['\"]{name}['\"]\s*,\s*(?:{_LITERAL})\s*\)"
              rf"|const\s+{name}\s*=\s*(?:{_LITERAL})\s*;")  # fmt: skip
    else:
        rx = rf"{re.escape(name)}\s*=\s*(?:{_LITERAL})\s*;"
    found = {next(g for g in d.groups() if g is not None) for d in re.finditer(rx, code)}
    if len(found) == 1:
        return {"text": found.pop(), "side": side}, ""
    row = re.search(
        rf"{re.escape(name)}\s*=\s*\$\w+(?:\[\s*['\"](\w+)['\"]\s*\]|->(\w+))\s*;", code
    )
    if m.group("var") and row:
        return {"col": row.group(1) or row.group(2), "side": side}, ""
    return None, f"the salt {name} is not one fixed text or a column of the row: not reproduced"


def _password_refs(code: str, name: str) -> list[str]:
    """`$_POST['password']` and the variables assigned from it (also trimmed)."""
    direct = rf"\$_(?:POST|REQUEST)\[\s*['\"]{re.escape(name)}['\"]\s*\]"
    refs = [direct]
    for m in re.finditer(rf"(\$\w+)\s*=\s*(?:trim\(\s*|\(string\)\s*)?{direct}", code):
        refs.append(re.escape(m.group(1)))
    return refs


def password_scheme(code: str, name: str) -> tuple[str | None, str, dict[str, str] | None]:
    """How the code checks the password input `name`: (hash, "", salt or None), or
    (None, why, None) when the seed cannot reproduce it."""
    ref = "(?:" + "|".join(_password_refs(code, name)) + ")"
    if re.search(rf"password_verify\(\s*{ref}", code):
        return "bcrypt", "", None
    call = r"\b(?:(?P<fn>md5|sha1)\(|hash\(\s*['\"](?P<algo>\w+)['\"]\s*,)\s*"
    for side, rx in (("before", rf"{call}(?:{_SALT})\s*\.\s*{ref}\s*\)"),
                     ("after", rf"{call}{ref}\s*\.\s*(?:{_SALT})\s*\)")):  # fmt: skip
        m = re.search(rx, code)
        if not m:
            continue
        fn = m.group("fn") or m.group("algo")
        if fn not in HASHES:
            return None, f"the password is hashed with {fn}: not reproduced", None
        salt, why = _salt(m, code, side)
        return (fn, "", salt) if salt else (None, why, None)
    if re.search(rf"\b(?:md5|sha1|hash)\s*\((?:[^();]*\.\s*{ref}|\s*{ref}\s*\.)", code):
        return None, "the password is salted or concatenated in a way that is not reproduced", None
    scheme, why = _plain_scheme(code, ref)
    return scheme, why, None


def _plain_scheme(code: str, ref: str) -> tuple[str | None, str]:
    for fn in ("md5", "sha1"):
        if re.search(rf"\b{fn}\(\s*{ref}\s*\)", code):
            return fn, ""
    if re.search(rf"\bhash\(\s*['\"]sha256['\"]\s*,\s*{ref}\s*\)", code):
        return "sha256", ""
    if re.search(r"\b(crypt|hash|hash_hmac)\(", code):
        return None, "the password is hashed with a function the seed does not reproduce"
    if re.search(rf"{ref}\s*(?:===?|!==?)|(?:===?|!==?)\s*{ref}", code) or re.search(
        rf"['\"][^'\"]*=\s*'?[\"']?\s*\.\s*(?:mysql_real_escape_string\()?{ref}", code
    ):
        return "plain", ""
    return None, "how the password is checked is not visible in the code"


def derive_credentials(
    spec: EndpointSpec, code: str, cols: dict[str, list[tuple[str, str]]]
) -> tuple[dict[str, Any] | None, str]:
    """Credentials for a login endpoint, or (None, why) when it looks like one but the
    seed cannot reproduce its check; (None, "") when it is not a login endpoint."""
    posts = spec.inputs.get("POST", []) + spec.inputs.get("REQUEST", [])
    pw = [p for p in posts if _PASS.search(p)]
    if not pw or not spec.session_writes:
        return None, ""
    users = [p for p in posts if p not in pw and _USER.search(p)]
    if len(pw) != 1 or len(users) != 1:
        return None, f"login inputs are ambiguous (password {pw}, user {users})"
    scheme, why, salt = password_scheme(code, pw[0])
    if scheme is None:
        return None, f"login: {why}"
    named = [
        (t, c)
        for t in spec.reads
        for c, _ in cols.get(t, [])
        if _PASS.search(c) and re.search(rf"\b{re.escape(c)}\b", code)
    ]
    if len(named) != 1:
        return None, f"login: the password column is not clear ({named or 'none named'})"
    table, pcol = named[0]
    ucols = [
        (c, ty)
        for c, ty in cols[table]
        if c != pcol and c.lower() != "id" and not c.lower().endswith("_id")
        and _USER.search(c) and re.search(rf"\b{re.escape(c)}\b", code)
    ]  # fmt: skip
    same = [x for x in ucols if x[0].lower() == users[0].lower()]  # the input's own name
    ucols = same or ucols
    if len(ucols) != 1 or not re.match(r"(VAR)?CHAR|TEXT", ucols[0][1].upper()):
        return None, f"login: the user name column is not clear ({[c for c, _ in ucols]})"
    ucol = ucols[0][0]
    types = dict(cols[table])
    salt_col = salt.get("col") if salt else None
    salt_type = types.get(salt_col or "", "").upper()
    if salt_col and (salt_col in (pcol, ucol) or not re.match(r"(VAR)?CHAR|TEXT", salt_type)):
        return None, f"login: the salt column {salt_col!r} is not a text column of {table}"
    probe = {"hash": scheme, **({"salt": salt} if salt else {})}
    size = re.match(r"(?:VAR)?CHAR\((\d+)\)", types[pcol].upper())
    if size and len(password_hash(probe, 1)) > int(size.group(1)):
        return None, (f"login: the column {pcol} ({types[pcol]}) is too short for the "
                      f"{scheme} hash the code checks")  # fmt: skip
    return {
        **({"salt": salt} if salt else {}),
        "route": spec.route,
        "table": table,
        "user_col": ucol,
        "pass_col": pcol,
        "hash": scheme,
        "user_input": users[0],
        "pass_input": pw[0],
        "other_inputs": [p for p in posts if p not in (pw[0], users[0])],
        "writes_session": list(spec.session_writes),
        "users": [
            {"row": i, "username": text_value(ucol, i), "password": PASSWORD.format(i=i)}
            for i in range(1, LOGIN_USERS + 1)
        ],
    }, ""


def link_logins(specs: list[EndpointSpec]) -> None:
    """Give every endpoint that reads a session key the login endpoint writes its login
    step. Several login endpoints writing the same key: no pick, a note says why."""
    logins = [s for s in specs if s.credentials]
    for s in specs:
        if s.credentials or not s.session:
            continue
        reads = set(s.inputs.get("SESSION", []))
        hits = [lg for lg in logins if reads & set(lg.session_writes)]
        if len(hits) == 1:
            s.login = dict(hits[0].credentials or {})
            s.login["keys"] = sorted(reads & set(hits[0].session_writes))
        elif len(hits) > 1:
            s.login_note = (
                f"several endpoints write the session key(s) it reads "
                f"({', '.join(h.route for h in hits)}): login cases need a person to pick one"
            )


def _form(cred: dict[str, Any], user: str, password: str) -> dict[str, str]:
    form = {cred["user_input"]: user, cred["pass_input"]: password}
    return form | {o: "1" for o in cred.get("other_inputs", [])}


def credential_cases(spec: EndpointSpec) -> list[Case]:
    """For the login endpoint itself: good logins, wrong password, unknown user, empty
    password, the user name in capitals (MySQL compares case-insensitively)."""
    from lma.modeb.spec import Case

    cred = spec.credentials or {}
    u1, u2 = cred["users"][0], cred["users"][1]
    rows = [
        ("login-ok-1", u1["username"], u1["password"], "good login"),
        ("login-ok-2", u2["username"], u2["password"], "good login, another user"),
        ("login-bad-password", u1["username"], WRONG, "wrong password"),
        ("login-unknown-user", "nobody", u1["password"], "unknown user"),
        ("login-empty-password", u1["username"], "", "empty password"),
        ("login-upper", u1["username"].upper(), u1["password"], "user name in capitals"),
    ]
    return [
        Case(cid, "POST", spec.route, form=_form(cred, u, p), why=why) for cid, u, p, why in rows
    ]


def sequence_cases(spec: EndpointSpec, base: Case) -> list[Case]:
    """For an endpoint behind the login: log in (one cookie jar), then `base`'s request."""
    from lma.modeb.spec import Case

    cred = spec.login or {}
    u1, u2 = cred["users"][0], cred["users"][1]
    rows = [
        ("login-seq-1", u1["username"], u1["password"], "logged in through the login endpoint"),
        ("login-seq-2", u2["username"], u2["password"], "logged in as another user"),
        ("login-seq-bad-password", u1["username"], WRONG, "login failed: wrong password"),
        ("login-seq-unknown-user", "nobody", u1["password"], "login failed: unknown user"),
    ]
    out = []
    for cid, u, p, why in rows:
        step = {"method": "POST", "path": cred["route"], "query": {}, "form": _form(cred, u, p),
                "why": f"login as {u!r}"}  # fmt: skip
        out.append(
            Case(cid, base.method, base.path, dict(base.query), dict(base.form), why=why,
                 session=None, steps=[step])
        )  # fmt: skip
    return out
