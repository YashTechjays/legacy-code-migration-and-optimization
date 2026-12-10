"""Behaviour spec per endpoint (Mode B): deterministic facts from the graph and the source,
the synthetic seed, the cases (some hidden from the agent), and later the recordings.

Facts: route + legacy script, request inputs (superglobals read), tables read / written
(the graph's READS / WRITES edges), response shape (headers set, JSON or HTML), external
calls, session use. No model: the model only writes the new code from spec + source.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from lma.adapters.php.phpstan import JUGGLING
from lma.ir import IRGraph
from lma.modeb.login import credential_cases, password_hash, sequence_cases, text_value
from lma.modeb.outbound import find_outbound

_INPUT = re.compile(r"\$_(GET|POST|REQUEST|COOKIE|SESSION|SERVER)\[\s*['\"](\w+)['\"]\s*\]")
_HEADER = re.compile(r"header\(\s*['\"]([^'\"]+)['\"]")
_DBNAME = re.compile(r"dbname=(\w+)|mysql_select_db\(\s*['\"](\w+)['\"]")
# numeric literals the code compares against (`$total > 100`, `100 <= $x`); `=>` / `->`
# are not comparisons
_BOUNDARY = re.compile(
    r"(?<![=\-<>])(?:<=|>=|<|>|===|!==|==|!=)\s*(-?\d+(?:\.\d+)?)\b"
    r"|\b(-?\d+(?:\.\d+)?)\s*(?:<=|>=|<(?![<?])|>(?!=)|===|!==|==|!=)"
)
MAX_BOUNDARIES = 4
_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*|#[^\n]*", re.S)
# `$_SESSION['k'] = ...` (a write; `==` is a read)
_SESSION_WRITE = re.compile(r"\$_SESSION\[\s*['\"](\w+)['\"]\s*\]\s*=(?!=)")
_OUTBOUND = re.compile(r"\bcurl_init\b|\bfsockopen\s*\(|file_get_contents\(\s*['\"]?https?:", re.I)
# `'notify_by_' . $channel`: a function name built from a variable (dynamic dispatch)
_DYN_PREFIX = re.compile(r"['\"]([A-Za-z_]\w*_)['\"]\s*\.\s*\$\w+")
_INT_CAST = re.compile(r"\(int\)\s*\$_(GET|POST|REQUEST)\[\s*['\"](\w+)['\"]\s*\]")


@dataclass
class Case:
    id: str
    method: str
    path: str
    query: dict[str, str] = field(default_factory=dict)
    form: dict[str, str] = field(default_factory=dict)
    hidden: bool = False  # held out: never shown to the agent, only used to verify
    why: str = ""
    # $_SESSION before the request (None: no session cookie sent). Primed into the shared
    # session store for both the legacy app and the migrated one.
    session: dict[str, str] | None = None
    # raw request body sent as application/json (None: no JSON body). Raw text, so malformed
    # JSON can be a case too.
    json_body: str | None = None
    # requests sent first, sharing one cookie jar with this one (a login flow): each is
    # {method, path, query, form, why}; every step's response and side effects are compared
    steps: list[dict[str, Any]] | None = None
    # anti-forgery token of this request (None: the endpoint asks for none): "valid" (a
    # token fetched just before, same cookie jar), "missing" (cookie only), "wrong"
    antiforgery: str | None = None


@dataclass
class EndpointSpec:
    project: str
    repo: str
    route: str  # public path, e.g. /api/invoice
    script: str  # legacy file, repo-relative
    pattern: str  # rewrite pattern routing to the script
    method: str
    inputs: dict[str, list[str]] = field(default_factory=dict)  # GET/POST/SESSION -> names
    int_inputs: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    headers: list[str] = field(default_factory=list)
    response: str = "html"  # json | html
    database: str = "app"
    externals: list[str] = field(default_factory=list)
    session: bool = False
    files: list[str] = field(default_factory=list)  # legacy files the endpoint runs
    boundaries: list[str] = field(default_factory=list)  # numbers the code compares with
    # PHPStan findings in the endpoint's files (D25): type juggling, removed APIs, ...
    static_findings: list[dict[str, Any]] = field(default_factory=list)
    # Rector (dry run) findings in the endpoint's files: constructs removed, changed in
    # meaning or deprecated between PHP versions (lma/adapters/php/rector.py)
    upgrade_findings: list[dict[str, Any]] = field(default_factory=list)
    # session keys the code reads -> synthetic values to prime them with (first = default)
    session_values: dict[str, list[str]] = field(default_factory=dict)
    # other services the endpoint calls over HTTP: stubbed in the sandbox, calls recorded
    stubs: list[dict[str, Any]] = field(default_factory=list)
    mail: bool = False  # mail() is called: messages are captured and compared
    cases: list[Case] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    language: str = "php"  # source language of the legacy endpoint
    # typed parameters with their binding source (.NET: route / query / body / header)
    params: list[dict[str, Any]] = field(default_factory=list)
    body_model: dict[str, Any] | None = None  # JSON body schema from the request DTO
    # MVC model bound from the posted form: the properties the action binds, with their
    # validation attributes ({type, properties, bind: the [Bind(Include)] list or None})
    form_model: dict[str, Any] | None = None
    rules: list[dict[str, str]] = field(default_factory=list)  # rule pack guidance that applies
    input_bounds: list[str] = field(default_factory=list)  # `qty <= 0`: inputs vs literals
    session_writes: list[str] = field(default_factory=list)  # $_SESSION keys the code sets
    # a login endpoint: how it checks credentials and the synthetic users (lma.modeb.login)
    credentials: dict[str, Any] | None = None
    # an endpoint behind a login: the login endpoint's credentials + the session keys
    login: dict[str, Any] | None = None
    login_note: str = ""  # why no login flow was derived ("" = none needed / derived)
    # the action checks an anti-forgery token: {field, page: {path, query}} - the form
    # field's name and the legacy page that issues the token (lma.modeb.antiforgery)
    antiforgery: dict[str, Any] | None = None

    @property
    def name(self) -> str:
        """Unit name: the route, with the verb when the endpoint answers one method only."""
        return self.route if self.method == "ANY" else f"{self.method} {self.route}"

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", f"{self.repo}-{self.name}".lower()).strip("-")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def endpoints(g: IRGraph, repo: str) -> list[tuple[str, str, str]]:
    """(route, script, pattern) per HTTP endpoint of the repo. A rewrite rule wins over the
    raw script path it targets."""
    out: dict[str, tuple[str, str, str]] = {}
    for nid, n in g.nodes.items():
        if not nid.startswith("Endpoint:") or n.repo != repo:
            continue
        if n.props.get("endpoint_kind") != "http":
            continue
        route = n.name.split(" ", 1)[1]
        target = str(n.props.get("target") or n.path)
        pattern = str(n.props.get("rewrite_pattern") or "^" + re.escape(route.lstrip("/")) + "$")
        if target not in out or n.props.get("rewrite_pattern"):
            out[target] = (route, target, pattern)
    return sorted(out.values())


def _included(root: Path, script: str) -> list[str]:
    """The script plus what it requires (static paths only), transitively."""
    seen: list[str] = []
    todo = [script]
    inc = re.compile(
        r"(?:require|include)(?:_once)?\s*\(?\s*(__DIR__\s*\.\s*|dirname\(__FILE__\)\s*\.\s*)?"
        r"['\"]([^'\"]+\.php)['\"]"
    )
    while todo:
        f = todo.pop()
        if f in seen or not (root / f).is_file():
            continue
        seen.append(f)
        base = Path(f).parent
        for m in inc.finditer((root / f).read_text(encoding="utf-8", errors="replace")):
            rel = m.group(2).lstrip("/")
            # __DIR__-relative, or relative to the script's folder (PHP's cwd for php -S)
            todo.append(_normal((base / rel).as_posix()))
            if not m.group(1):
                todo.append(_normal((Path(script).parent / rel).as_posix()))
    return seen


def build_spec(
    project: str, repo: str, root: Path, g: IRGraph, route: str, script: str, pattern: str
) -> EndpointSpec:
    files = [str(Path(f)) for f in _included(root, script)]
    files = [f for f in dict.fromkeys(_normal(f) for f in files) if (root / f).is_file()]
    text = "\n".join((root / f).read_text(encoding="utf-8", errors="replace") for f in files)
    spec = EndpointSpec(project, repo, route, script, pattern, "ANY", files=files)
    spec.session_writes = list(dict.fromkeys(_SESSION_WRITE.findall(text)))
    for m in _INPUT.finditer(text):
        kind, name = m.group(1), m.group(2)
        if kind == "SESSION" and _SESSION_WRITE.match(text, m.start()):
            continue  # written here, not read: nothing to prime
        spec.inputs.setdefault(kind, [])
        if name not in spec.inputs[kind]:
            spec.inputs[kind].append(name)
    spec.int_inputs = sorted({n for _, n in _INT_CAST.findall(text)})
    spec.headers = sorted(set(_HEADER.findall(text)))
    code = _COMMENT.sub("", text)
    spec.boundaries = list(dict.fromkeys(a or b for a, b in _BOUNDARY.findall(code)))[
        :MAX_BOUNDARIES
    ]
    spec.response = (
        "json" if "json_encode" in text or any("json" in h for h in spec.headers) else "html"
    )
    dbm = _DBNAME.search(text)
    if dbm:
        spec.database = dbm.group(1) or dbm.group(2)
    spec.session = "session_start" in text or "SESSION" in spec.inputs
    if spec.session:
        spec.session_values = session_values(spec.inputs.get("SESSION", []), code)
    if re.search(r"\bmail\s*\(", code):
        spec.externals.append("mail()")
        spec.mail = True
    fn_ids = {nid for nid, n in g.nodes.items() if n.repo == repo and n.path in files}
    calls_http = []
    for e in g.edges.values():
        if e.src in fn_ids and e.kind.value in ("READS", "WRITES"):
            table = e.dst.split(":")[-1]
            (spec.reads if e.kind.value == "READS" else spec.writes).append(table)
        if e.src in fn_ids and e.kind.value == "CALLS_HTTP":
            calls_http.append(e)
    if _OUTBOUND.search(code):
        spec.externals.append("HTTP")
        # the raw text: outbound.py strips comments without cutting `//` inside URLs
        spec.stubs, problem = http_stubs(text, calls_http)
        if problem:
            spec.unsupported.append(problem)
    spec.reads = sorted(set(spec.reads))
    spec.writes = sorted(set(spec.writes))
    return spec


def _normal(p: str) -> str:
    parts: list[str] = []
    for x in p.replace("\\", "/").split("/"):
        if x in ("", "."):
            continue
        if x == ".." and parts:
            parts.pop()
        else:
            parts.append(x)
    return "/".join(parts)


def session_values(keys: list[str], code: str) -> dict[str, list[str]]:
    """Synthetic values for each session key (never client data). `*_id` keys get ids of
    seeded rows. A key the code turns into a function name (`'notify_by_' . $channel`) gets
    the suffixes of the functions that exist with that prefix, so every recorded branch is a
    real one; which branch production takes is still decided at runtime, never guessed."""
    defined = re.findall(r"function\s+(\w+)\s*\(", code)
    dispatch: list[str] = []
    for prefix in dict.fromkeys(_DYN_PREFIX.findall(code)):
        dispatch += [f[len(prefix) :] for f in defined if f.startswith(prefix) and f != prefix]
    out: dict[str, list[str]] = {}
    used_dispatch = False
    for k in keys:
        low = k.lower()
        if low in ("id", "uid", "userid") or low.endswith("_id"):
            out[k] = ["1", "2"]
        elif dispatch and not used_dispatch:
            out[k] = dispatch[:3]
            used_dispatch = True
        elif any(w in low for w in ("lang", "locale")):
            out[k] = ["en", "de"]
        else:
            out[k] = [f"{low}-1", f"{low}-2"]
    return out


def _base_text(scheme: str, host: str, port: int) -> str:
    default = 443 if scheme == "https" else 80
    return f"{scheme}://{host}" + ("" if port == default else f":{port}")


def http_stubs(code: str, edges: list[Any]) -> tuple[list[dict[str, Any]], str]:
    """The services the endpoint calls, as stub targets: (stubs, problem or "").
    Addresses come from the call sites' address expressions, evaluated from literals and
    constants (lma.modeb.outbound), and from the graph's CALLS_HTTP edges (which also name
    the endpoint called, for its recorded responses). HTTPS is served by a TLS stub with
    a throwaway CA; client certificates, pinning, own CA bundles and addresses built at
    runtime stay with a person."""
    found = find_outbound(code)
    bases = set(found.stubs)
    calls = [
        {"url": str(e.props.get("url") or ""), "method": str(e.props.get("method") or "ANY"),
         "endpoint": e.dst}
        for e in edges
    ]  # fmt: skip
    for c in calls:
        m = re.match(r"(https?)://([A-Za-z0-9.\-]+)(?::(\d+))?(?:[/?#]|$)", c["url"], re.I)
        if m:
            scheme = m.group(1).lower()
            bases.add((scheme, m.group(2).lower(),
                       int(m.group(3) or (443 if scheme == "https" else 80))))  # fmt: skip
    problems = list(found.problems)
    if not bases and not problems:
        problems.append("calls another service at an address the spec cannot read: needs a person")
    stubs = []
    for scheme, host, port in sorted(bases):
        b = _base_text(scheme, host, port)
        if host in ("localhost", "127.0.0.1"):
            problems.append(f"calls {b} on the app's own host: needs a person")
            continue
        stubs.append(
            {"base": b, "scheme": scheme, "host": host, "port": port,
             "calls": [c for c in calls if c["url"].startswith(b)],
             "legacy_verifies_tls": found.verifies_tls}
        )  # fmt: skip
    return stubs, "; ".join(dict.fromkeys(problems))


SEED_N = 3  # base rows per table


JUGGLING_VALUES = (
    ("0", "string zero (falsy in PHP)"),
    ("", "empty string"),
    (" 1", "leading space (numeric in PHP)"),
    ("1.0", "decimal form of 1"),
    ("1e0", "exponent form of 1"),
)


def make_cases(spec: EndpointSpec) -> list[Case]:
    """Deterministic cases from the inputs: typical, missing, wrong type, PHP type juggling.
    Every third distinct case is hidden from the agent."""
    path = spec.route
    cases: list[Case] = []
    gets = spec.inputs.get("GET", []) + spec.inputs.get("REQUEST", [])
    posts = spec.inputs.get("POST", [])
    if posts:
        name = posts[0]
        vals = [
            ("1", "existing row"),
            ("2", "another existing row"),
            ("999", "no such row"),
            ("abc", "not a number"),
            ("2x", "numeric prefix (PHP juggling)"),
            ("3", "third row"),
            ("-1", "negative"),
        ]
        for i, (v, why) in enumerate(vals):
            form = {name: v, **{o: "1" for o in posts[1:]}}
            cases.append(Case(f"post-{i}", "POST", path, form=form, why=why))
        cases.append(Case("post-missing", "POST", path, form={}, why="input missing"))
        cases.append(Case("get-no-input", "GET", path, why="GET without POST data"))
        for k, b in enumerate(spec.boundaries):  # seed rows SEED_N+1.. hold the boundaries
            for j, why in enumerate(("at", "just above")):
                form = {name: str(SEED_N + 1 + 2 * k + j), **{o: "1" for o in posts[1:]}}
                cases.append(
                    Case(f"post-b{k}{'ab'[j]}", "POST", path, form=form, why=f"row {why} {b}")
                )
    elif gets:
        name = gets[0]
        today = date.today()
        vals = [
            (str(today.year), "current year"),
            (str(today.year - 1), "last year"),
            ("1999", "year with no data"),
            ("abc", "not a number"),
            (f"{today.year}x", "numeric prefix"),
        ]
        for i, (v, why) in enumerate(vals):
            cases.append(Case(f"get-{i}", "GET", path, query={name: v}, why=why))
        cases.append(Case("get-missing", "GET", path, why="input missing (default)"))
    else:
        cases.append(Case("get", "GET", path, why="plain request"))
        cases.append(Case("post", "POST", path, form={"x": "1"}, why="unexpected POST"))
    juggling = sorted({f["category"] for f in spec.static_findings} & JUGGLING)
    if juggling and (posts or gets):
        # PHPStan saw loose comparisons / truthiness in this endpoint: add the values where
        # PHP's answer differs from a strict language. The legacy run decides what is right.
        why_all = ", ".join(juggling)
        for i, (v, why) in enumerate(JUGGLING_VALUES):
            if posts:
                form = {posts[0]: v, **{o: "1" for o in posts[1:]}}
                cases.append(Case(f"post-j{i}", "POST", path, form=form, why=f"{why} ({why_all})"))
            else:
                cases.append(
                    Case(f"get-j{i}", "GET", path, query={gets[0]: v}, why=f"{why} ({why_all})")
                )
    if spec.session_values:
        first = {k: v[0] for k, v in spec.session_values.items()}
        for c in cases:
            c.session = dict(first)
        base = cases[0]
        for j in range(1, max(len(v) for v in spec.session_values.values())):
            alt = {k: v[min(j, len(v) - 1)] for k, v in spec.session_values.items()}
            cases.append(
                Case(f"session-{j}", base.method, path, dict(base.query), dict(base.form),
                     why=f"session {alt}", session=alt)
            )  # fmt: skip
        cases.append(
            Case("no-session", base.method, path, dict(base.query), dict(base.form),
                 why="no session cookie (not logged in)", session=None)
        )  # fmt: skip
    if spec.credentials:  # the login endpoint itself: good and failed logins
        cases += credential_cases(spec)
    if spec.login and cases:  # behind a login: log in first (one cookie jar), then the request
        cases += sequence_cases(spec, cases[0])
    for i, c in enumerate(cases):
        c.hidden = i % 3 == 2
    return cases


# ---------------------------------------------------------------- synthetic seed
def table_columns(schema_sql: str) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for stmt in sqlglot.parse(schema_sql, read="mysql"):
        if not isinstance(stmt, exp.Create) or stmt.kind != "TABLE":
            continue
        schema = stmt.this
        if not isinstance(schema, exp.Schema):
            continue
        name = schema.this.name
        cols = []
        for c in schema.expressions:
            if isinstance(c, exp.ColumnDef):
                kind = c.args.get("kind")
                cols.append((c.name, kind.sql("mysql") if kind is not None else "TEXT"))
        out[name] = cols
    return out


def seed_rows(
    tables: dict[str, list[tuple[str, str]]],
    n: int = 3,
    today: date | None = None,
    boundaries: list[str] | None = None,
    credentials: dict[str, Any] | None = None,
) -> list[str]:
    """Synthetic rows (never client data): ids 1..n, *_id columns point at existing rows,
    dates in the last weeks, statuses cycling through common values. For every boundary
    the endpoint compares with, two more rows: numbers at the boundary and just above.
    With `credentials` (a login endpoint, lma.modeb.login), row i of the credential table
    stores the synthetic password `lma-pass-<i>` the way the code hashes it."""
    today = today or date.today()
    extra: list[tuple[float, bool]] = [
        (float(b), above) for b in (boundaries or []) for above in (False, True)
    ]
    stmts = []
    for t, cols in tables.items():
        for i in range(1, n + len(extra) + 1):
            edge = extra[i - n - 1] if i > n else None
            vals = []
            for name, typ in cols:
                ty, low = typ.upper(), name.lower()
                if credentials and t == credentials["table"] and name == credentials["pass_col"]:
                    vals.append(f"'{password_hash(credentials, i)}'")
                elif low == "id":
                    vals.append(str(i))
                elif low.endswith("_id"):
                    vals.append(str((i - 1) % n + 1))
                elif ty.startswith(("INT", "BIGINT", "SMALLINT", "TINYINT")):
                    vals.append(str(int(edge[0]) + edge[1] if edge else i * 10))
                elif ty.startswith(("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE")):
                    v = edge[0] + 0.01 * edge[1] if edge else i * 12.5 + 0.25
                    vals.append(f"{v:.2f}")
                elif ty.startswith(("DATETIME", "TIMESTAMP")):
                    vals.append(f"'{(today - timedelta(days=7 * i)).isoformat()} 10:0{i}:00'")
                elif ty.startswith("DATE"):
                    vals.append(f"'{(today - timedelta(days=7 * i)).isoformat()}'")
                else:
                    vals.append(f"'{text_value(name, i)}'")
            names = ", ".join(f"`{c}`" for c, _ in cols)
            # synthetic literals generated above from the schema, never from user input
            stmts.append(f"INSERT INTO `{t}` ({names}) VALUES ({', '.join(vals)})")  # noqa: S608
    return stmts
