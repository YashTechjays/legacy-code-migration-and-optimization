"""YARP routes for Mode A (.NET -> .NET 10) web units, endpoint by endpoint.

Inputs (all deterministic):
- the graph: Endpoint nodes and their EXPOSES edges, whose properties carry the raw routing
  facts from the Roslyn sidecar (controller, action / [ActionName], area, MVC vs Web API,
  unnormalised attribute template, declared verbs); Module -CONTAINS-> File gives the unit
  (.csproj) of each handler;
- the route registrations in the repo's C# source (RouteConfig / WebApiConfig /
  AreaRegistration): MapRoute, MapHttpRoute, MapPageRoute, IgnoreRoute,
  EnableFriendlyUrls. String literals only; anything else is reported, not guessed;
- the unit statuses from the Mode A evidence: only a `verified` unit's routes go to the
  migrated cluster. Everything else, and every request no route matches, goes to legacy.

Output: one YARP route per distinct (path template, methods), with ClusterId legacy or
migrated, so moving one endpoint is editing one ClusterId. Conflicts (the same route from
two units) and overlaps between routes that go to different clusters are flagged for a
person, and conflicting routes stay on legacy.
"""

from __future__ import annotations

import json
import posixpath
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.ir import EdgeKind, IRGraph, NodeKind

LEGACY, MIGRATED = "legacy", "migrated"
WEB_TYPES = {"mvc", "webapi", "webforms", "wcf-service", "web"}
OPTIONAL = "<optional>"  # UrlParameter.Optional / RouteParameter.Optional
NONLITERAL = "<non-literal>"
# Inline constraints that MVC 5 / Web API 2 and ASP.NET Core both know (YARP matches with
# ASP.NET Core routing). Anything else is dropped from the template and flagged.
CORE_CONSTRAINTS = {
    "int",
    "bool",
    "datetime",
    "decimal",
    "double",
    "float",
    "guid",
    "long",
    "minlength",
    "maxlength",
    "length",
    "min",
    "max",
    "range",
    "alpha",
    "regex",
    "required",
}
FALLBACK_ORDER = 100_000
DEFAULT_MVC = (
    "{controller}/{action}/{id}",
    {"controller": "Home", "action": "Index", "id": OPTIONAL},
)
DEFAULT_API = ("api/{controller}/{id}", {"id": OPTIONAL})


# ---------------------------------------------------------------- C# route registrations


def strip_comments(src: str) -> str:
    """Comments -> spaces (newlines kept, so line numbers hold); strings untouched."""
    out, i, n = [], 0, len(src)
    while i < n:
        c, nxt = src[i], src[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            j = src.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif c == "/" and nxt == "*":
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", src[i:j]))
            i = j
        elif c == '"' or (c == "@" and nxt == '"'):
            j = _string_end(src, i)
            out.append(src[i:j])
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _string_end(src: str, i: int) -> int:
    verbatim = src[i] == "@"
    j = i + (2 if verbatim else 1)
    while j < len(src):
        if verbatim and src[j] == '"':
            if src[j + 1 : j + 2] == '"':
                j += 2
                continue
            return j + 1
        if not verbatim and src[j] == "\\":
            j += 2
            continue
        if not verbatim and src[j] in '"\n':
            return j + 1
        j += 1
    return j


def _call_args(src: str, open_paren: int) -> tuple[list[str], int]:
    """Top-level comma-separated arguments of the call whose '(' is at `open_paren`."""
    args, depth, start, i = [], 0, open_paren + 1, open_paren
    while i < len(src):
        c = src[i]
        if c == '"' or (c == "@" and src[i + 1 : i + 2] == '"'):
            i = _string_end(src, i)
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                args.append(src[start:i].strip())
                return [a for a in args if a], i
        elif c == "," and depth == 1:
            args.append(src[start:i].strip())
            start = i + 1
        i += 1
    return [], i


def _literal(expr: str) -> str | None:
    e = expr.strip()
    m = re.fullmatch(r'@"((?:[^"]|"")*)"', e, re.S)
    if m:
        return m.group(1).replace('""', '"')
    m = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', e)
    if m:
        return m.group(1).encode().decode("unicode_escape")
    if e == "null":
        return ""
    return None


def _anon(expr: str) -> dict[str, str] | None:
    """`new { a = "x", id = UrlParameter.Optional }` -> {a: x, id: OPTIONAL}."""
    m = re.fullmatch(r"new\s*\{(.*)\}", expr.strip(), re.S)
    if not m:
        return None
    out: dict[str, str] = {}
    body = "(" + m.group(1) + ")"
    parts, _ = _call_args(body, 0)
    for p in parts:
        k, sep, v = p.partition("=")
        if not sep:
            continue
        val = v.strip()
        if val.endswith(("UrlParameter.Optional", "RouteParameter.Optional")):
            out[k.strip()] = OPTIONAL
        else:
            lit = _literal(val)
            out[k.strip()] = NONLITERAL if lit is None else lit
    return out


@dataclass
class RouteReg:
    kind: str  # mvc | api | page | ignore | friendly-urls
    path: str  # file of the registration
    line: int
    name: str = ""
    template: str | None = None  # None: not a string literal
    defaults: dict[str, str] = field(default_factory=dict)
    constraints: dict[str, str] = field(default_factory=dict)
    page: str = ""  # MapPageRoute: physical file (~/X.aspx)
    area: str = ""
    problems: list[str] = field(default_factory=list)


_CALL = re.compile(
    r"\b(MapRoute|MapHttpRoute|MapPageRoute|IgnoreRoute|Ignore|EnableFriendlyUrls)\s*\("
)
_AREA_NAME = re.compile(r"\bAreaName\b\s*(?:=>|\{\s*get\s*\{\s*return)\s*\"([^\"]+)\"", re.S)
_PARAMS = {
    "MapRoute": ["name", "url", "defaults", "constraints", "namespaces"],
    "MapHttpRoute": ["name", "routeTemplate", "defaults", "constraints", "handler"],
    "MapPageRoute": [
        "routeName",
        "routeUrl",
        "physicalFile",
        "checkPhysicalUrlAccess",
        "defaults",
        "constraints",
        "dataTokens",
    ],
    "IgnoreRoute": ["url", "constraints"],
    "Ignore": ["url", "constraints"],
}


def parse_registrations(path: str, text: str) -> list[RouteReg]:
    src = strip_comments(text)
    area_m = _AREA_NAME.search(src)
    area = area_m.group(1) if area_m else ""
    out: list[RouteReg] = []
    for m in _CALL.finditer(src):
        fn = m.group(1)
        line = src.count("\n", 0, m.start()) + 1
        if fn == "EnableFriendlyUrls":
            out.append(RouteReg("friendly-urls", path, line))
            continue
        args, _ = _call_args(src, m.end() - 1)
        named: dict[str, str] = {}
        pos: list[str] = []
        for a in args:
            nm = re.match(r"^([A-Za-z_]\w*)\s*:(?!:)\s*(.*)$", a, re.S)
            if nm:
                named[nm.group(1)] = nm.group(2)
            else:
                pos.append(a)
        params = list(_PARAMS[fn])
        if fn == "MapRoute" and len(pos) >= 3 and re.match(r"new\s*(string\s*)?\[", pos[2]):
            params = ["name", "url", "namespaces"]  # MapRoute(name, url, string[] namespaces)
        vals = dict(zip(params, pos, strict=False)) | named
        kind = {"MapRoute": "mvc", "MapHttpRoute": "api", "MapPageRoute": "page"}.get(fn, "ignore")
        tmpl_expr = vals.get("url") or vals.get("routeTemplate") or vals.get("routeUrl") or ""
        reg = RouteReg(kind, path, line, area=area if kind == "mvc" else "")
        reg.name = _literal(vals.get("name") or vals.get("routeName") or "") or ""
        reg.template = _literal(tmpl_expr) if tmpl_expr else None
        if reg.template is None and kind == "ignore":
            continue  # e.g. EF's modelBuilder...Ignore(x => x.Prop): not a route registration
        if reg.template is None:
            reg.problems.append(f"route template is not a string literal: {tmpl_expr[:60]}")
        for key, attr in (("defaults", "defaults"), ("constraints", "constraints")):
            if key in vals:
                d = _anon(vals[key])
                if d is None:
                    reg.problems.append(f"{key} not an anonymous object: {vals[key][:60]}")
                else:
                    setattr(reg, attr, d)
        if kind == "page":
            reg.page = _literal(vals.get("physicalFile", "")) or ""
            if not reg.page:
                reg.problems.append("page route without a literal physical file")
        out.append(reg)
    return out


_CUSTOM = re.compile(
    r"\bIRouteProvider\b|\bRouteDescriptor\b|\bnew\s+(?:System\.Web\.Routing\.)?Route\s*\("
)


def scan_registrations(root: Path, files: list[str]) -> list[RouteReg]:
    """Literal route registrations, plus one `custom` entry per file that builds routes in
    code (IRouteProvider / RouteDescriptor / new Route(...)): those are not extracted."""
    out: list[RouteReg] = []
    for f in sorted(files):
        if not f.endswith(".cs"):
            continue
        try:
            text = (root / f).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        if _CALL.search(text):
            out += parse_registrations(f, text)
        src = strip_comments(text) if _CUSTOM.search(text) else ""
        m = _CUSTOM.search(src)
        if m:
            out.append(
                RouteReg(
                    "custom",
                    f,
                    src.count("\n", 0, m.start()) + 1,
                    problems=[
                        "routes built in code (IRouteProvider / "
                        "RouteDescriptor / new Route): not extracted"
                    ],
                )
            )
    return out


# ---------------------------------------------------------------- templates


_TOKEN = re.compile(r"\{([^{}]*)\}")


@dataclass
class Param:
    name: str
    catch_all: bool = False
    optional: bool = False
    default: str | None = None
    constraints: list[str] = field(default_factory=list)


def parse_param(body: str) -> Param:
    catch = body.startswith("*")
    body = body.lstrip("*")
    optional = body.endswith("?")
    body = body.rstrip("?")
    default = None
    if "=" in body:
        body, default = body.split("=", 1)
    name, *cons = body.split(":")
    return Param(name.strip(), catch, optional, default, [c for c in cons if c])


def to_core(template: str) -> tuple[str, list[str]]:
    """MVC 5 / Web API 2 attribute template -> ASP.NET Core template (YARP Match.Path).
    Keeps constraints both know; drops others (flagged: the route then matches more)."""
    notes: list[str] = []

    def conv(m: re.Match[str]) -> str:
        p = parse_param(m.group(1))
        keep = []
        for c in p.constraints:
            base = c.split("(", 1)[0].lower()
            if base in CORE_CONSTRAINTS:
                keep.append(c)
            else:
                notes.append(
                    f"constraint '{c}' on {{{p.name}}} is not an ASP.NET Core "
                    "constraint; dropped, so the route matches more than legacy"
                )
        s = ("*" if p.catch_all else "") + p.name + "".join(":" + c for c in keep)
        if p.default is not None:
            s += "=" + p.default
        elif p.optional:
            s += "?"
        return "{" + s + "}"

    t = template.lstrip("~").strip()
    t = "/" + t.lstrip("/")
    return _TOKEN.sub(conv, t), notes


def instantiate(
    template: str,
    defaults: dict[str, str],
    constraints: dict[str, str],
    values: dict[str, str],
) -> list[str] | None:
    """Paths (ASP.NET Core templates) under which a conventional route reaches the
    handler with these values (controller / action / area). None: the route cannot reach
    it. The shorter forms come from trailing segments that have defaults (e.g. /, /Home)."""
    segs = [s for s in template.strip("/").split("/") if s]
    names = {parse_param(b).name.lower() for s in segs for b in _TOKEN.findall(s)}
    for key, val in values.items():
        if key in names:
            rx = constraints.get(key)
            if rx and rx != NONLITERAL and not re.fullmatch(rx, val, re.I):
                return None
        elif key in ("controller", "action") or (key == "area" and val):
            d = defaults.get(key)
            if d is None or d == NONLITERAL or d.lower() != val.lower():
                return None
    rendered: list[str] = []
    omittable: list[bool] = []
    for s in segs:
        toks = _TOKEN.findall(s)
        if s.startswith("{") and s.endswith("}") and len(toks) == 1:
            p = parse_param(toks[0])
            key = p.name.lower()
            if key in values:
                v = values[key]
                d = defaults.get(p.name, p.default)
                rendered.append(v)
                omittable.append(d not in (None, NONLITERAL, OPTIONAL) and d.lower() == v.lower())
                continue
            d = defaults.get(p.name, p.default)
            opt = p.optional or d is not None
            cons = [c for c in p.constraints if c.split("(", 1)[0].lower() in CORE_CONSTRAINTS]
            body = ("*" if p.catch_all else "") + p.name + "".join(":" + c for c in cons)
            rendered.append("{" + body + ("?" if opt and not p.catch_all else "") + "}")
            omittable.append(opt or p.catch_all)
        else:

            def sub(m: re.Match[str]) -> str:
                p = parse_param(m.group(1))
                return values.get(p.name.lower(), "{" + p.name + "}")

            rendered.append(_TOKEN.sub(sub, s))
            omittable.append(False)
    # an optional parameter is only optional when everything after it may be left out
    for i in range(len(rendered)):
        if rendered[i].endswith("?}") and not all(omittable[i + 1 :]):
            rendered[i] = rendered[i][:-2] + "}"
            omittable[i] = False
    first = len(segs)
    while first > 0 and omittable[first - 1]:
        first -= 1
    paths = []
    for k in range(first, len(segs) + 1):
        # a form ending just before an optional parameter is covered by the longer form
        if (
            k < len(segs)
            and rendered[k].startswith("{")
            and (rendered[k].endswith("?}") or rendered[k].startswith("{*"))
        ):
            continue
        paths.append("/" + "/".join(rendered[:k]))
    return paths


def _norm(path: str) -> str:
    def p(m: re.Match[str]) -> str:
        x = parse_param(m.group(1))
        return "{*}" if x.catch_all else ("{?}" if x.optional or x.default else "{}")

    return _TOKEN.sub(p, path.lower().rstrip("/")) or "/"


def _segments(path: str) -> list[str]:
    return [s for s in _norm(path).strip("/").split("/") if s]


def overlaps(a: str, b: str) -> bool:
    """Could one request path match both templates? Constraints are ignored (so this
    errs towards reporting an overlap)."""

    def lit(s: str) -> bool:
        return "{" not in s

    def go(x: list[str], y: list[str]) -> bool:
        if not x and not y:
            return True
        if (x and x[0] == "{*}") or (y and y[0] == "{*}"):
            return True
        if not x:
            return all(s == "{?}" for s in y)
        if not y:
            return all(s == "{?}" for s in x)
        sx, sy = x[0], y[0]
        if lit(sx) and lit(sy) and sx != sy:  # two different literal segments
            return False
        if go(x[1:], y[1:]):
            return True
        return (sx == "{?}" and go(x[1:], y)) or (sy == "{?}" and go(x, y[1:]))

    return go(_segments(a), _segments(b))


# ---------------------------------------------------------------- endpoints -> routes


@dataclass
class Handler:
    function: str
    endpoint: str  # the graph's Endpoint name, e.g. "GET /api/Brands"
    unit: str  # .csproj path ("" when the file is in no project)
    kind: str  # route_kind
    path: str
    line: int
    facts: dict[str, Any]


@dataclass
class YarpRoute:
    path: str
    methods: list[str]  # [] = any method
    unit: str
    cluster: str
    status: str
    kind: str
    handlers: list[str]
    evidence: list[str]
    notes: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)  # for a person


def _units(g: IRGraph, repo: str) -> tuple[dict[str, str], dict[str, str]]:
    """file path -> unit (.csproj path); unit -> project_type."""
    file_unit: dict[str, str] = {}
    types: dict[str, str] = {}
    for n in g.nodes.values():
        if n.kind == NodeKind.MODULE and n.repo == repo and n.path:
            types[n.path] = str(n.props.get("project_type", ""))
    for e in g.edges_of(EdgeKind.CONTAINS):
        src = g.nodes.get(e.src)
        dst = g.nodes.get(e.dst)
        if (
            src and dst and src.kind == NodeKind.MODULE and dst.kind == NodeKind.FILE
            and src.repo == repo and dst.path
        ):  # fmt: skip
            file_unit[dst.path] = src.path or ""
    return file_unit, types


def collect_handlers(g: IRGraph, repo: str) -> tuple[list[Handler], dict[str, str], dict[str, str]]:
    file_unit, types = _units(g, repo)
    dirs = sorted(((posixpath.dirname(u), u) for u in types), key=lambda x: -len(x[0]))

    def unit_of(path: str) -> str:
        if path in file_unit:
            return file_unit[path]
        # a project that lists no files (or an SDK-style one): the folder it sits in
        return next((u for d, u in dirs if not d or path.startswith(d + "/")), "")

    out = []
    for e in g.edges_of(EdgeKind.EXPOSES):
        fn, ep = g.nodes.get(e.src), g.nodes.get(e.dst)
        if fn is None or ep is None or fn.repo != repo or ep.kind != NodeKind.ENDPOINT:
            continue
        facts = dict(e.props)
        out.append(
            Handler(
                fn.uid,
                ep.name,
                unit_of(fn.path or ""),
                str(facts.get("route_kind") or ep.props.get("route_kind") or ""),
                fn.path or "",
                fn.line_start or 0,
                facts,
            )
        )
    out.sort(key=lambda h: (h.unit, h.path, h.line, h.function))
    every = {
        n.path: unit_of(n.path)
        for n in g.nodes.values()
        if n.kind == NodeKind.FILE and n.repo == repo and n.path
    }
    return out, every, types


def unit_statuses(evidence_dir: Path | None) -> dict[str, str]:
    """unit id (.csproj path) -> status from Mode A evidence; empty if none ran."""
    out: dict[str, str] = {}
    if evidence_dir is None or not evidence_dir.is_dir():
        return out
    for p in sorted(evidence_dir.glob("*.json")):
        try:
            ev = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if ev.get("kind") == "unit-evidence" and isinstance(ev.get("unit"), dict):
            out[ev["unit"]["id"]] = str(ev.get("status", "unknown"))
    return out


def _unit_name(unit: str) -> str:
    return posixpath.splitext(posixpath.basename(unit))[0] if unit else "(no project)"


def _unit_dir(unit: str) -> str:
    return posixpath.dirname(unit)


def build_routes(
    g: IRGraph,
    repo: str,
    root: Path,
    statuses: dict[str, str],
    *,
    apps: list[str] | None = None,
    assume_migrated: list[str] | None = None,
    move: list[str] | None = None,
) -> dict[str, Any]:
    """Every endpoint of the chosen web units -> YARP route candidates, then merged,
    checked for conflicts / overlaps, and assigned a cluster. `assume_migrated` (units)
    and `move` (route paths) are previews, labelled as such: evidence decides for real."""
    handlers, file_unit, types = collect_handlers(g, repo)
    assumed = set(assume_migrated or [])

    def picked(unit: str) -> bool:
        if apps:
            return unit in apps or _unit_name(unit) in apps
        # test projects reference MVC too, but nobody routes traffic to them
        is_test = re.search(r"\.Tests?$", _unit_name(unit)) is not None
        return types.get(unit, "") in WEB_TYPES and not is_test

    skipped: dict[str, int] = {}
    chosen: list[Handler] = []
    for h in handlers:
        if picked(h.unit):
            chosen.append(h)
        else:
            k = f"{_unit_name(h.unit)} ({types.get(h.unit) or 'no project'})"
            skipped[k] = skipped.get(k, 0) + 1
    units = sorted({h.unit for h in chosen})
    files_by_unit: dict[str, list[str]] = {u: [] for u in units}
    for f, u in file_unit.items():
        if u in files_by_unit:
            files_by_unit[u].append(f)
    regs: dict[str, list[RouteReg]] = {
        u: scan_registrations(root, fs) for u, fs in files_by_unit.items()
    }
    notes: list[str] = []
    cands: list[YarpRoute] = []
    pages: dict[str, list[Handler]] = {}
    for h in chosen:
        if h.kind == "page":
            pages.setdefault(h.endpoint.split(" ", 1)[1].lower(), []).append(h)
    for u in units:
        rs = regs[u]
        mvc = [r for r in rs if r.kind == "mvc" and r.template is not None]
        api = [r for r in rs if r.kind == "api" and r.template is not None]
        friendly = any(r.kind == "friendly-urls" for r in rs)
        uh = [h for h in chosen if h.unit == u]
        if any(h.kind == "conventional" and not h.facts.get("api") for h in uh) and not mvc:
            mvc = [RouteReg("mvc", "", 0, "assumed default", DEFAULT_MVC[0], dict(DEFAULT_MVC[1]))]
            notes.append(
                f"{_unit_name(u)}: no MapRoute found; assumed the MVC template default "
                f"{DEFAULT_MVC[0]} (Home/Index) - a person confirms"
            )
        if any(h.kind == "conventional" and h.facts.get("api") for h in uh) and not api:
            api = [RouteReg("api", "", 0, "assumed default", DEFAULT_API[0], dict(DEFAULT_API[1]))]
            notes.append(
                f"{_unit_name(u)}: no MapHttpRoute found; assumed the Web API template "
                f"default {DEFAULT_API[0]} - a person confirms"
            )
        custom = [r for r in rs if r.kind == "custom"]
        for r in rs:
            if r.kind == "custom":
                continue
            for p in r.problems:
                notes.append(
                    f"{_unit_name(u)}: {r.path}:{r.line} {p}: not routed from this "
                    "registration (a person checks)"
                )
        if custom:
            notes.append(
                f"{_unit_name(u)}: {len(custom)} file(s) build routes in code (e.g. "
                + ", ".join(f"{r.path}:{r.line}" for r in custom[:3])
                + "); those URLs are not extracted and the unit's conventional routes are "
                "flagged (a person maps them)"
            )
        for h in uh:
            got = _routes_for(h, mvc, api, friendly)
            for c in got:
                if any("assumed default" in n for n in c.notes):
                    c.flags.append("route table not found in source; template default assumed")
            if custom and h.kind == "conventional":
                for c in got:
                    c.flags.append(
                        "unit also builds routes in code (IRouteProvider / "
                        "new Route): these URLs may differ"
                    )
            cands += got
        for r in rs:
            if r.kind != "page" or r.template is None or not r.page:
                continue
            target = "/" + r.page.lstrip("~").lstrip("/")
            phs = pages.get(target.lower())
            if not phs:
                notes.append(
                    f"{_unit_name(u)}: {r.path}:{r.line} page route to {r.page}, "
                    "which has no endpoint in the graph; not routed"
                )
                continue
            for p in instantiate(r.template, r.defaults, r.constraints, {}) or []:
                cands.append(
                    YarpRoute(
                        p,
                        [],
                        phs[0].unit,
                        "",
                        "",
                        "page-route",
                        [h.function for h in phs],
                        [f"{r.path}:{r.line}"],
                        [f"MapPageRoute {r.name!r} -> {r.page}"],
                    )
                )
    routes = _merge(cands)
    moved = {_norm(p) for p in move or []}
    for rt in routes:
        st = statuses.get(rt.unit, "not migrated")
        if rt.unit in assumed or _unit_name(rt.unit) in assumed:
            st = f"assumed verified (preview; evidence says: {st})"
            rt.cluster = MIGRATED
        else:
            rt.cluster = MIGRATED if st == "verified" else LEGACY
        if _norm(rt.path) in moved:
            st = f"moved to migrated (preview; evidence says: {st})"
            rt.cluster = MIGRATED
        rt.status = st
        if rt.flags and rt.cluster == MIGRATED:
            rt.cluster = LEGACY
            rt.notes.append("kept on legacy until a person resolves the flag")
    _flag_overlaps(routes)
    return {
        "repo": repo,
        "units": [
            {
                "unit": u,
                "name": _unit_name(u),
                "type": types.get(u, ""),
                "status": statuses.get(u, "not migrated"),
                "registrations": [asdict(r) for r in regs[u]],
            }
            for u in units
        ],
        "skipped_endpoints": skipped,
        "handlers": len(chosen),
        "routes": [asdict(r) for r in routes],
        "notes": notes,
    }


def _routes_for(
    h: Handler, mvc: list[RouteReg], api: list[RouteReg], friendly: bool
) -> list[YarpRoute]:
    f, ev = h.facts, [f"{h.path}:{h.line}"]
    verbs = list(f.get("verbs") or [])
    route_path = h.endpoint.split(" ", 1)[1] if " " in h.endpoint else h.endpoint
    out: list[YarpRoute] = []

    def add(path: str, methods: list[str], kind: str, notes: list[str] | None = None) -> None:
        out.append(
            YarpRoute(
                path, sorted(methods), h.unit, "", "", kind, [h.function], ev, list(notes or [])
            )
        )

    if h.kind == "attribute":
        tmpl = str(f.get("template") or "")
        if not tmpl:
            add(
                route_path,
                verbs,
                "attribute",
                ["no raw template on the edge; used the graph's normalised route"],
            )
        else:
            core, notes = to_core(tmpl)
            add(core, verbs, "attribute", notes)
        if str(f.get("action", "")).endswith("Async") and f.get("framework") == "aspnet":
            out[-1].notes.append(
                "action name ends in Async: ASP.NET Core strips the suffix by "
                "default (SuppressAsyncSuffixInActionNames); check the URL"
            )
    elif h.kind == "conventional":
        vals = {"controller": str(f.get("controller", "")), "area": str(f.get("area", ""))}
        is_api = bool(f.get("api"))
        tables = api if is_api else mvc
        for reg in tables:
            if reg.template is None or (reg.area != vals["area"] and not is_api):
                continue
            v = dict(vals)
            names = {parse_param(b).name.lower() for b in _TOKEN.findall(reg.template)}
            if not is_api or "action" in names:
                v["action"] = str(f.get("action", ""))
            paths = instantiate(reg.template, reg.defaults, reg.constraints, v)
            for p in paths or []:
                note = [f"conventional route {reg.name!r} ({reg.template})"]
                if is_api and not verbs:
                    note.append("Web API action with no known verb: any method")
                if str(f.get("action", "")).endswith("Async"):
                    note.append(
                        "action name ends in Async: ASP.NET Core strips the suffix by "
                        "default; check the migrated URL"
                    )
                add(p, verbs, "webapi" if is_api else "mvc", note)
        if not out:
            add(
                route_path,
                verbs,
                "conventional",
                [
                    "no registered route reaches this action; "
                    "used the graph's route (a person checks)"
                ],
            )
            out[-1].flags.append("no route registration reaches this action")
    elif h.kind == "page":
        add(route_path, [], "page")
        base = posixpath.basename(route_path).lower()
        folder = posixpath.dirname(route_path)
        if base == "default.aspx":
            add(folder or "/", [], "page", ["IIS default document"])
        if friendly and route_path.lower().endswith(".aspx"):
            add(
                route_path[:-5] + "/{**segments}",
                [],
                "page",
                ["FriendlyUrls: extensionless URL, extra segments allowed"],
            )
    elif h.kind in ("asmx", "wcf"):
        svc = route_path.rsplit("/", 1)[0]  # /X.svc/Operation -> /X.svc
        add(
            svc,
            [],
            h.kind,
            ["service file: all operations share it (SOAP selects the operation by SOAPAction)"],
        )
        add(svc + "/{**rest}", [], h.kind, ["REST / HTTP-POST bindings and ?wsdl sub-paths"])
    elif h.kind == "handler":
        add(route_path, [], "handler")
    else:
        add(route_path, verbs, h.kind or "unknown", ["unknown route kind"])
        out[-1].flags.append(f"unknown route kind {h.kind!r}")
    return out


def _merge(cands: list[YarpRoute]) -> list[YarpRoute]:
    """One route per (template, methods). An action without a verb takes any method, so
    a verb-specific overload on the same path and unit folds into it."""
    by_path: dict[str, list[YarpRoute]] = {}
    for c in cands:
        by_path.setdefault(_norm(c.path), []).append(c)
    out: list[YarpRoute] = []
    for _, group in sorted(by_path.items()):
        units = sorted({c.unit for c in group})
        any_method = any(not c.methods for c in group)
        if len(units) == 1 and any_method:
            buckets = [group]
        else:
            ms: dict[tuple[str, ...], list[YarpRoute]] = {}
            for c in group:
                ms.setdefault(tuple(c.methods), []).append(c)
            buckets = list(ms.values())
        for b in buckets:
            first = b[0]
            r = YarpRoute(
                first.path,
                sorted({m for c in b for m in c.methods}) if all(c.methods for c in b) else [],
                first.unit,
                "",
                "",
                first.kind,
                sorted({h for c in b for h in c.handlers}),
                sorted({e for c in b for e in c.evidence}),
                sorted({n for c in b for n in c.notes}),
                sorted({f for c in b for f in c.flags}),
            )
            bunits = sorted({c.unit for c in b})
            if len(bunits) > 1:
                r.unit = bunits[0]
                r.flags.append(
                    "defined by more than one unit ("
                    + ", ".join(_unit_name(u) for u in bunits)
                    + "): a person decides which app serves it"
                )
            out.append(r)
    out.sort(key=lambda r: (_norm(r.path), r.methods))
    return out


def _flag_overlaps(routes: list[YarpRoute]) -> None:
    for i, a in enumerate(routes):
        for b in routes[i + 1 :]:
            if a.cluster == b.cluster:
                continue
            if a.methods and b.methods and not set(a.methods) & set(b.methods):
                continue
            if _norm(a.path) != _norm(b.path) and overlaps(a.path, b.path):
                msg = (
                    "overlaps {other} ({cl}): YARP picks by route precedence (literal "
                    "beats parameter), legacy by registration order; a person checks"
                )
                a.flags.append(msg.format(other=b.path, cl=b.cluster))
                b.flags.append(msg.format(other=a.path, cl=a.cluster))
            elif _norm(a.path) == _norm(b.path):
                a.flags.append(f"same path as {b.path} {b.methods or 'any'} on {b.cluster}")
                b.flags.append(f"same path as {a.path} {a.methods or 'any'} on {a.cluster}")


# ---------------------------------------------------------------- rendering


def _route_id(i: int, r: dict[str, Any]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", r["path"].lower()).strip("-")[:40] or "root"
    return f"{r['cluster']}-{i:03d}-{slug}"


def render_yarp_config(
    result: dict[str, Any],
    legacy: str = "http://legacy.internal/",
    migrated: str = "http://migrated.internal/",
) -> str:
    """appsettings `ReverseProxy` section. Every endpoint has an explicit route; move one
    endpoint by editing its ClusterId. Requests no route matches go to legacy."""
    rs: dict[str, Any] = {}
    for i, r in enumerate(result["routes"]):
        match: dict[str, Any] = {"Path": r["path"]}
        if r["methods"]:
            match["Methods"] = r["methods"]
        rs[_route_id(i, r)] = {
            "ClusterId": r["cluster"],
            "Match": match,
            "Metadata": {
                "lma.unit": r["unit"],
                "lma.status": r["status"],
                "lma.kind": r["kind"],
                "lma.handlers": ", ".join(h.split(":", 2)[-1] for h in r["handlers"])[:500],
                "lma.evidence": ", ".join(r["evidence"])[:500],
                "lma.flags": "; ".join(r["flags"])[:500],
            },
        }
    rs["legacy-fallback"] = {
        "ClusterId": LEGACY,
        "Order": FALLBACK_ORDER,
        "Match": {"Path": "/{**catch-all}"},
    }
    doc = {
        "ReverseProxy": {
            "Routes": rs,
            "Clusters": {
                LEGACY: {"Destinations": {LEGACY: {"Address": legacy}}},
                MIGRATED: {"Destinations": {MIGRATED: {"Address": migrated}}},
            },
        }
    }
    return json.dumps(doc, indent=2) + "\n"


def render_routes_md(result: dict[str, Any]) -> str:
    rs = result["routes"]
    flagged = [r for r in rs if r["flags"]]
    out = [
        f"# YARP routes: {result['repo']}",
        "",
        f"{len(rs)} routes from {result['handlers']} endpoint handlers in "
        f"{len(result['units'])} web unit(s); {sum(r['cluster'] == MIGRATED for r in rs)} to "
        f"the migrated app, {sum(r['cluster'] == LEGACY for r in rs)} to legacy; "
        f"{len(flagged)} flagged for a person. Unmatched requests go to legacy.",
        "",
        "| unit | type | status |",
        "|---|---|---|",
    ]
    out += [f"| {u['name']} | {u['type']} | {u['status']} |" for u in result["units"]]
    if result["skipped_endpoints"]:
        out += [
            "",
            "Endpoints in units that are not web apps (not routed): "
            + ", ".join(f"{k}: {v}" for k, v in result["skipped_endpoints"].items()),
        ]
    out += [
        "",
        "| path | methods | cluster | unit | kind | handlers | flags |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rs:
        hs = ", ".join(h.split(":", 2)[-1].rsplit(".", 1)[-1] for h in r["handlers"])
        out.append(
            f"| `{r['path']}` | {','.join(r['methods']) or 'any'} | {r['cluster']} | "
            f"{_unit_name(r['unit'])} | {r['kind']} | {hs[:80]} | "
            f"{'; '.join(r['flags'])[:160].replace('|', '/')} |"
        )
    if result["notes"]:
        out += ["", "Notes:", ""] + [f"- {n}" for n in result["notes"]]
    return "\n".join(out) + "\n"
