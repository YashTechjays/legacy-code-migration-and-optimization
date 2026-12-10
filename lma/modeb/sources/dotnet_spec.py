"""Behaviour spec per ASP.NET (Core) endpoint, deterministic: route and verb from the graph
(Roslyn sidecar Endpoint nodes), code reached from the action (CALLS edges, interface calls
resolved to the classes that implement them: dependency injection), tables read / written
by that code, typed parameters with their binding source and the JSON body model parsed
from the C# source. Cases come from the parameter types and the B2 rule pack's values.
No model is involved.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from lma.ir import IRGraph
from lma.modeb import antiforgery
from lma.modeb.spec import Case, EndpointSpec
from lma.paths.b2_dotnet_python import RulePack

# C# type -> case kind (the rule pack's `cases` keys)
SIMPLE: dict[str, str] = {
    **dict.fromkeys(("int", "long", "short", "byte", "uint", "ulong", "Int32", "Int64"), "int"),
    **dict.fromkeys(("decimal", "double", "float", "Decimal", "Double"), "decimal"),
    **dict.fromkeys(("bool", "Boolean"), "bool"),
    **dict.fromkeys(("string", "String", "Guid", "char"), "string"),
    **dict.fromkeys(("DateTime", "DateTimeOffset", "DateOnly"), "datetime"),
}
INJECTED = {"CancellationToken", "HttpContext", "HttpRequest", "ClaimsPrincipal"}
BIND_ATTRS = {"FromQuery": "query", "FromRoute": "route", "FromBody": "body",
              "FromForm": "form", "FromHeader": "header", "FromServices": "services"}  # fmt: skip
VALIDATION = ("Required", "Range", "MinLength", "MaxLength", "StringLength", "EmailAddress",
              "RegularExpression", "Url", "Phone")  # fmt: skip
_CULTURE = re.compile(r"culture|locale|lang", re.I)
_LIST = re.compile(r"^(?:List|IList|IEnumerable|ICollection|IReadOnlyList|IReadOnlyCollection)"
                   r"<(.+)>$|^(.+)\[\]$")  # fmt: skip
_ATTR = re.compile(r"\[([^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*)\]")
_PROP = re.compile(
    r"((?:\[[^\]]*\]\s*)*)public\s+(?:required\s+|virtual\s+|override\s+)*"
    r"([\w.<>,?\[\] ]+?)\s+(\w+)\s*\{\s*get;",
)
_BOUND = re.compile(  # `qty <= 0`, `price < 0`, `discountPct > 100`
    r"\b([A-Za-z_]\w*)\s*(<=|>=|<|>|==|!=)\s*(-?\d+(?:\.\d+)?)m?\b"
)
_CONN_NAME = re.compile(r"GetConnectionString\(\s*\"([^\"]+)\"")
MAX_BOUNDS = 4


# ------------------------------------------------------------------ C# source parsing
def split_top(text: str, sep: str = ",") -> list[str]:
    """Split on `sep` outside brackets, generics and string literals."""
    out, depth, cur, quote = [], 0, [], ""
    for ch in text:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        elif ch == sep and depth == 0:
            out.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def _attrs(text: str) -> tuple[list[tuple[str, list[str], dict[str, str]]], str]:
    """Leading attribute lists -> [(name, positional args, named args)], rest of the text."""
    found: list[tuple[str, list[str], dict[str, str]]] = []
    rest = text.strip()
    while rest.startswith("["):
        m = _ATTR.match(rest)
        if not m:
            break
        for one in split_top(m.group(1)):
            name, _, args = one.partition("(")
            pos, named = [], {}
            for a in split_top(args.rstrip(")")) if args else []:
                k, eq, v = a.partition("=")
                if eq and re.fullmatch(r"\s*\w+\s*", k) and not v.startswith("="):
                    named[k.strip()] = v.strip().strip('"')
                else:
                    pos.append(a.strip().strip('"'))
            found.append((name.strip().removesuffix("Attribute").split(".")[-1], pos, named))
        rest = rest[m.end() :].strip()
    return found, rest


@dataclass
class Param:
    name: str
    type: str
    source: str  # route | query | body | form | header | services
    default: str | None = None
    bind_name: str = ""
    attrs: dict[str, list[str]] = field(default_factory=dict)

    @property
    def nullable(self) -> bool:
        return self.type.endswith("?")

    @property
    def base(self) -> str:
        return self.type.rstrip("?").split(".")[-1]

    @property
    def kind(self) -> str:
        if self.base in ("string", "String") and _CULTURE.search(self.name):
            return "culture"
        return SIMPLE.get(self.base, "object")

    def as_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"name": self.bind_name or self.name, "type": self.type,
                             "source": self.source, "kind": self.kind,
                             "default": self.default}  # fmt: skip
        if self.attrs:
            d["attributes"] = self.attrs
        return d


def method_params(source: str, method: str, line_start: int) -> list[Param] | None:
    """Parameters of `method` declared at or after `line_start` (1-based), or None."""
    lines = source.splitlines()
    text = "\n".join(lines[max(0, line_start - 1) :])
    m = re.search(rf"\b{re.escape(method)}\s*\(", text)
    if not m:
        return None
    depth, i = 1, m.end()
    while i < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        i += 1
    out = []
    for raw in split_top(text[m.end() : i - 1]):
        attrs, rest = _attrs(raw)
        rest, _, default = rest.partition("=")
        words = rest.replace("this ", "").split()
        if len(words) < 2:
            continue
        typ, name = " ".join(words[:-1]), words[-1]
        p = Param(name, typ, "", default.strip() or None)
        for a, pos, named in attrs:
            if a in BIND_ATTRS:
                p.source = BIND_ATTRS[a]
                p.bind_name = named.get("Name", "")
            elif a == "Bind":  # [Bind(Include = "Id,Name")]: the properties MVC may bind
                listed = named.get("Include") or (pos[0] if pos else "")
                p.attrs["Bind"] = [x.strip() for x in listed.split(",") if x.strip()]
            else:
                p.attrs[a] = pos
        out.append(p)
    return out


def binding_source(p: Param, route: str) -> str:
    """ASP.NET Core [ApiController] inference when no [From*] attribute is given."""
    if p.source:
        return p.source
    if p.base in INJECTED or re.match(r"I[A-Z]", p.base):
        return "services"
    if re.search(r"\{\*?" + re.escape(p.name) + r"\}", route, re.I):
        return "route"
    if p.kind != "object" or _LIST.match(p.base):
        return "query"
    return "body"


def _class_text(g: IRGraph, repo: str, root: Path, type_name: str) -> str | None:
    for n in g.nodes.values():
        if n.kind.value == "Class" and n.repo == repo and n.name.split(".")[-1] == type_name:
            if not n.path or not (root / n.path).is_file():
                return None
            lines = (root / n.path).read_text(encoding="utf-8", errors="replace").splitlines()
            return "\n".join(lines[(n.line_start or 1) - 1 : n.line_end or len(lines)])
    return None


def body_model(g: IRGraph, repo: str, root: Path, type_name: str, depth: int = 0) -> dict[str, Any]:
    """Properties of a request DTO (class properties or record positional parameters) with
    their validation attributes; nested DTOs and lists of DTOs are followed."""
    text = _class_text(g, repo, root, type_name)
    model: dict[str, Any] = {"type": type_name, "properties": []}
    if text is None or depth > 3:
        model["unknown"] = True
        return model
    props: list[tuple[str, str, list[tuple[str, list[str], dict[str, str]]]]] = []
    head = re.search(rf"record\s+(?:class\s+|struct\s+)?{re.escape(type_name)}\s*\(", text)
    if head:  # positional record
        params = method_params(text, type_name, 1) or []
        props = [(p.type, p.name, [(k, v, {}) for k, v in p.attrs.items()]) for p in params]
    for m in _PROP.finditer(text):
        attrs, _ = _attrs(m.group(1))
        props.append((m.group(2).strip(), m.group(3), attrs))
    for typ, name, attrs in props:
        lm = _LIST.match(typ.rstrip("?"))
        item = (lm.group(1) or lm.group(2)).strip() if lm else None
        base = (item or typ).rstrip("?").split(".")[-1]
        p: dict[str, Any] = {
            "name": name,
            "json": name[:1].lower() + name[1:],  # System.Text.Json web defaults: camelCase
            "type": typ,
            "kind": SIMPLE.get(base, "object"),
            "list": item is not None,
            "nullable": typ.endswith("?"),
            "validation": {a: pos for a, pos, _ in attrs if a in VALIDATION},
        }
        if p["kind"] == "object":
            p["model"] = body_model(g, repo, root, base, depth + 1)
        model["properties"].append(p)
    return model


def form_model(g: IRGraph, repo: str, root: Path, p: Param) -> dict[str, Any]:
    """The model an MVC 5 action binds from the posted form: simple-typed properties only
    (a nested object is posted as `Parent.Child` fields: not generated), limited to the
    parameter's [Bind(Include = ...)] list when there is one."""
    model = body_model(g, repo, root, p.base)
    bind = p.attrs.get("Bind")
    keep = {b.lower() for b in bind} if bind else None
    model["bind"] = bind or None
    model["properties"] = [
        x for x in model["properties"]
        if x["kind"] != "object" and not x["list"] and (keep is None or x["name"].lower() in keep)
    ]  # fmt: skip
    return model


# ------------------------------------------------------------------ graph
def dotnet_endpoints(g: IRGraph, repo: str) -> list[tuple[str, str, str]]:
    """(verb, route, action function uid) per HTTP endpoint of the repo."""
    exposes = {e.dst: e.src for e in g.edges.values() if e.kind.value == "EXPOSES"}
    out = []
    for nid, n in g.nodes.items():
        if not nid.startswith("Endpoint:") or n.repo != repo:
            continue
        if n.props.get("endpoint_kind") != "http" or nid not in exposes:
            continue
        verb, _, route = n.name.partition(" ")
        out.append((verb, route, exposes[nid]))
    return sorted(out, key=lambda t: (t[1].lower(), t[0]))


def reach(g: IRGraph, start: str, limit: int = 200) -> list[str]:
    """Functions run by the action: CALLS edges, interface methods expanded to the methods
    of the classes that implement the interface (how DI resolves them)."""
    calls: dict[str, list[str]] = {}
    for e in g.edges.values():
        if e.kind.value == "CALLS":
            calls.setdefault(e.src, []).append(e.dst)
    impls: dict[str, list[str]] = {}  # interface simple name -> class qualified names
    by_name: dict[tuple[str | None, str], list[str]] = {}  # (repo, Type::Method) -> overloads
    for n in g.nodes.values():
        if n.kind.value == "Class":
            for b in n.props.get("bases") or []:  # type: ignore[union-attr]
                impls.setdefault(str(b).split("<")[0].split(".")[-1], []).append(n.name)
        elif n.kind.value == "Function":
            by_name.setdefault((n.repo, n.name), []).append(n.uid)
    seen: list[str] = []
    todo = [start]
    while todo and len(seen) < limit:
        f = todo.pop(0)
        if f in seen or f not in g.nodes:
            continue
        seen.append(f)
        todo += calls.get(f, [])
        node = g.nodes[f]
        cls, _, meth = node.name.rpartition("::")
        sig = node.props.get("signature")
        for impl in impls.get(cls.split(".")[-1], []):
            # the implementing overload has the interface method's signature; if it is not
            # there (an explicit implementation, a generic base), take every overload
            same = f"Function:{node.repo}:{impl}::{sig}" if sig else ""
            todo += [same] if same in g.nodes else by_name.get((node.repo, f"{impl}::{meth}"), [])
    return seen


def _source_lines(root: Path, path: str, a: int, b: int) -> str:
    p = root / path
    if not p.is_file():
        return ""
    return "\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[a - 1 : b])


# ------------------------------------------------------------------ spec
UNSUPPORTED = (
    (re.compile(r"\bHttpClient\b|\bWebClient\b|\bWebRequest\.Create"
                r"|\bGet(?:String|FromJson)?Async\(\s*\""),
     "calls another service over HTTP: stubs for .NET sources are not built yet"),
    (re.compile(r"\bSmtpClient\b|\bMailKit\b"),
     "sends mail: mail capture for .NET is not built yet"),
    (re.compile(r"\bHttpContext\.Session\b|\bISession\b"), "uses session state: session priming "
     "for .NET is not built yet"),
    (re.compile(r"\[Authorize\b|\bUser\.Identity\b"), "needs an authenticated caller: auth "
     "priming for .NET is not built yet"),
    (re.compile(r"\bIFormFile\b"), "takes file uploads: multipart cases are not built yet"),
    (re.compile(r"\bBinaryFormatter\b|\bSerializeBinary\("),
     "answers with a BinaryFormatter payload (.NET's own binary format, no Python "
     "equivalent): needs a person"),
    (re.compile(r"\bServer\.MapPath\(|\bHostingEnvironment\.MapPath\("),
     "reads files from the web root (Server.MapPath): static files for the migrated app "
     "are not built yet"),
)  # fmt: skip


def build_dotnet_spec(
    project: str,
    repo: str,
    root: Path,
    g: IRGraph,
    verb: str,
    route: str,
    action: str,
    pack: RulePack,
    database: str,
) -> EndpointSpec:
    fn = g.nodes[action]
    reached = reach(g, action)
    files = list(dict.fromkeys(str(g.nodes[f].path) for f in reached if g.nodes[f].path))
    spec = EndpointSpec(project, repo, route, str(fn.path), "", verb, files=files,
                        response="json", database=database, language="csharp")  # fmt: skip
    code = "\n".join(
        _source_lines(root, str(g.nodes[f].path), g.nodes[f].line_start or 1,
                      g.nodes[f].line_end or 10**6)
        for f in reached
    )  # fmt: skip
    # the controller class (attributes such as [ApiController], [Authorize]) belongs to it too
    cls_name = fn.name.rpartition("::")[0]
    cls = next((n for n in g.nodes.values() if n.kind.value == "Class" and n.name == cls_name
                and n.repo == repo), None)  # fmt: skip
    head = ""
    if cls is not None and cls.path:
        head = _source_lines(root, str(cls.path), cls.line_start or 1, fn.line_start or 1)
    full = head + "\n" + code
    text = (root / str(fn.path)).read_text(encoding="utf-8", errors="replace")
    params = method_params(text, fn.name.rpartition("::")[2], fn.line_start or 1)
    if params is None:
        spec.unsupported.append("could not read the action's parameters: needs a person")
        params = []
    facts = next((e.props for e in g.edges.values() if e.kind.value == "EXPOSES"
                  and e.src == action and e.dst in g.nodes
                  and g.nodes[e.dst].name == f"{verb} {route}"), {})  # fmt: skip
    mvc = facts.get("framework") == "aspnet" and facts.get("api") is False
    if mvc:  # MVC 5 controller action: a view or a redirect, not a JSON API
        spec.response = "html"
    for p in params:
        p.source = binding_source(p, route)
        if mvc and p.source == "body":  # MVC 5 binds a model from the posted form
            p.source = "form"
        if p.source == "services":
            continue
        spec.params.append(p.as_dict())
        key = p.source.upper()
        spec.inputs.setdefault(key, []).append(p.bind_name or p.name)
        if p.source == "body":
            spec.body_model = body_model(g, repo, root, p.base)
            files.append(next((str(n.path) for n in g.nodes.values() if n.kind.value == "Class"
                               and n.name.split(".")[-1] == p.base and n.path), ""))  # fmt: skip
        elif mvc and p.source == "form" and spec.form_model is None:
            spec.form_model = form_model(g, repo, root, p)
            if spec.form_model.get("unknown") or not spec.form_model["properties"]:
                spec.unsupported.append(
                    f"form model {p.base} of {p.name}: its properties could not be read"
                )
            files.append(next((str(n.path) for n in g.nodes.values() if n.kind.value == "Class"
                               and n.name.split(".")[-1] == p.base and n.path), ""))  # fmt: skip
        elif p.source in ("form", "header"):
            spec.unsupported.append(f"[From{p.source.title()}] input {p.name}: not built yet")
    spec.files = [f for f in dict.fromkeys(files) if f]
    for e in g.edges.values():
        if e.src in reached and e.kind.value in ("READS", "WRITES"):
            (spec.reads if e.kind.value == "READS" else spec.writes).append(e.dst.split(":")[-1])
    spec.reads = sorted(set(spec.reads))
    spec.writes = sorted(set(spec.writes))
    names = {p["name"].lower() for p in spec.params}
    spec.input_bounds = list(dict.fromkeys(
        f"{m.group(1)} {m.group(2)} {m.group(3)}" for m in _BOUND.finditer(code)
        if m.group(1).lower() in names
    ))[:MAX_BOUNDS]  # fmt: skip
    spec.rules = [r.as_spec() for r in pack.matching(full)]
    if any(c.isupper() for c in route):
        spec.rules.append({
            "id": "route-case", "area": "routing",
            "guidance": "ASP.NET Core routing ignores case; FastAPI does not: serve the "
            "route in any letter case (one case asks for the lower-case path).",
        })  # fmt: skip
    for rx, why in UNSUPPORTED:
        if rx.search(full):
            spec.unsupported.append(why)
    own = _source_lines(root, str(fn.path), fn.line_start or 1, fn.line_end or 10**6)
    cls_src = (_source_lines(root, str(cls.path), cls.line_start or 1, cls.line_end or 10**6)
               if cls is not None and cls.path else "")  # fmt: skip
    if antiforgery.required(own, fn.name.rpartition("::")[2], cls_src):
        page = antiforgery.form_page(g, repo, route, action)
        if page is None:
            spec.unsupported.append(antiforgery.NO_PAGE)
        else:  # the page's typical request is filled in by the source adapter
            spec.antiforgery = {"field": antiforgery.FIELD, "page_action": page,
                                "page": {"path": route, "query": {}}}  # fmt: skip
    spec.externals = [why for rx, why in UNSUPPORTED if rx.search(full)]
    return spec


# ------------------------------------------------------------------ cases
def _fill(route: str, values: dict[str, str]) -> str:
    return re.sub(r"\{\*?(\w+)\}", lambda m: values.get(m.group(1), "1"), route)


def _typical(kind: str, pack: RulePack, seed: str, today: date) -> str:
    vals = pack.values(kind, today, seed)
    return vals[0][0] if vals else "1"


def seed_value(name: str, seeded: set[str]) -> str:
    """A string the synthetic seed holds for a column of that name (lma.modeb.spec.seed_rows
    writes '<column>-1'), so lookups by that value find a row."""
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
    if "email" in snake:
        return "user1@example.test"
    return f"{snake}-1" if snake in seeded else "text"


def _json_value(p: dict[str, Any], pack: RulePack, seeded: set[str], today: date) -> Any:
    kind = p["kind"]
    if kind == "object":
        v: Any = typical_body(p.get("model") or {}, pack, seeded, today)
    elif kind == "string":
        v = seed_value(p["name"], seeded)
    elif kind == "int":
        rng = p["validation"].get("Range")
        v = int(float(rng[0])) if rng else 1
    elif kind == "decimal":
        v = 10
    elif kind == "bool":
        v = True
    else:
        v = today.isoformat()
    return [v] if p.get("list") else v


def typical_body(model: dict[str, Any], pack: RulePack, seeded: set[str], today: date) -> Any:
    return {p["json"]: _json_value(p, pack, seeded, today) for p in model.get("properties", [])}


def _body_cases(model: dict[str, Any], pack: RulePack, seeded: set[str], today: date
                ) -> list[tuple[str, str]]:  # fmt: skip
    """(raw JSON, why): typical, then one change at a time per property."""
    base = typical_body(model, pack, seeded, today)
    dump = json.dumps
    out = [(dump(base), "typical body")]

    def with_(path: list[str | int], value: Any, drop: bool = False) -> str:
        doc = json.loads(dump(base))
        cur = doc
        for k in path[:-1]:
            cur = cur[k]
        if drop:
            del cur[path[-1]]
        else:
            cur[path[-1]] = value
        return dump(doc)

    def walk(m: dict[str, Any], prefix: list[str | int]) -> None:
        for p in m.get("properties", []):
            path = [*prefix, p["json"]]
            label = ".".join(str(x) for x in path)
            val = p["validation"]
            out.append((with_(path, None, drop=True), f"{label} missing"))
            out.append((with_(path, None), f"{label} null"))
            if p.get("list"):
                out.append((with_(path, []), f"{label} empty list"))
                if p["kind"] == "object" and p.get("model"):
                    walk(p["model"], [*path, 0])
                continue
            if p["kind"] == "int":
                out.append((with_(path, "abc"), f"{label} not a number"))
                out.append((with_(path, "2"), f"{label} number as a string"))
                out.append((with_(path, 999), f"{label} no such row" if label.lower().endswith(
                    "id") else f"{label} large"))  # fmt: skip
                if "Range" in val:
                    lo, hi = (int(float(x)) for x in val["Range"][:2])
                    out.extend([(with_(path, lo - 1), f"{label} below Range"),
                                (with_(path, hi), f"{label} at Range max"),
                                (with_(path, hi + 1), f"{label} above Range")])  # fmt: skip
            elif p["kind"] == "decimal":
                for v, why in pack.values("decimal", today)[1:6]:
                    out.append((with_(path, float(v)), f"{label} {why}"))
            elif p["kind"] == "string":
                out.append((with_(path, "nope"), f"{label} no such value"))
                out.append((with_(path, ""), f"{label} empty"))
                for lim in ("MaxLength", "StringLength"):
                    if lim in val:
                        out.append((with_(path, "x" * (int(val[lim][0]) + 1)), f"{label} too long"))
            elif p["kind"] == "object" and p.get("model"):
                walk(p["model"], path)

    walk(model, [])
    if model.get("properties"):
        pascal = {(k[:1].upper() + k[1:]): v for k, v in base.items()}
        out.append((dump(pascal), "PascalCase property names"))
        out.append((dump(base | {"unexpected": 1}), "unknown property"))
    out += [("{", "malformed JSON"), ("", "empty body"), ("[]", "array instead of an object")]
    return out


def _form_value(p: dict[str, Any], seeded: set[str], today: date) -> str:
    kind, val = p["kind"], p["validation"]
    if kind == "int":
        lo = int(float(val["Range"][0])) if "Range" in val else 1
        return str(max(lo, 1))
    if kind == "decimal":
        return "10.50"
    if kind == "bool":
        return "true"
    if kind == "datetime":
        return today.isoformat()
    return seed_value(p["name"], seeded)


def _form_cases(model: dict[str, Any], seeded: set[str], today: date
                ) -> list[tuple[dict[str, str], str]]:  # fmt: skip
    """(form fields, why): a typical valid form, then one field changed at a time: left
    out, empty, wrong type, the limits of its validation attributes. Field names are the
    property names (MVC model binding ignores their case)."""
    props = model.get("properties", [])
    base = {p["name"]: _form_value(p, seeded, today) for p in props}
    out: list[tuple[dict[str, str], str]] = [(dict(base), "typical form")]

    def one(name: str, value: str | None, why: str) -> None:
        form = {k: v for k, v in base.items() if k != name or value is not None}
        if value is not None:
            form[name] = value
        out.append((form, f"form: {name} {why}"))

    markup_done = False
    for p in props:
        name, kind, val = p["name"], p["kind"], p["validation"]
        one(name, None, "missing")
        one(name, "", "empty")
        if kind in ("int", "decimal"):
            one(name, "abc", "not a number")
            one(name, "-1", "negative")
            if "Range" in val:
                lo, hi = (int(float(x)) for x in val["Range"][:2])
                one(name, str(lo), "at Range min")
                one(name, str(hi), "at Range max")
                one(name, str(hi + 1), "above Range")
        if kind == "int":
            big = "no such row" if name.lower().endswith("id") else "large"
            one(name, "999", big)
            one(name, "1.5", "not a whole number")
        elif kind == "decimal":
            one(name, "1.234", "three decimals")
            one(name, "1,5", "decimal comma")
            one(name, "0", "zero")
        elif kind == "bool":
            one(name, "false", "false")
            one(name, "on", "not a boolean")
        elif kind == "datetime":
            one(name, "not-a-date", "not a date")
        elif kind == "string":
            for lim in ("MaxLength", "StringLength"):
                if lim in val:
                    one(name, "x" * (int(val[lim][0]) + 1), "too long")
            one(name, "x" * 300, "300 characters")
            if not markup_done:  # ASP.NET request validation rejects markup in a form field
                one(name, "<b>x</b>", "markup")
                markup_done = True
    if props:
        out.append(({k.lower(): v for k, v in base.items()}, "form: lower-case field names"))
        out.append((base | {"Unexpected": "1"}, "form: a field the model does not have"))
    out.append(({}, "form: empty"))
    return out


def make_dotnet_cases(spec: EndpointSpec, pack: RulePack, seeded: set[str],
                      today: date | None = None) -> list[Case]:  # fmt: skip
    """Typical request, then one input changed at a time (rule pack values per type, the
    numbers the code compares the input with), JSON body variants, and the route in lower
    case. Every third case is hidden from the agent."""
    today = today or date.today()
    route_p = [p for p in spec.params if p["source"] == "route"]
    query_p = [p for p in spec.params if p["source"] == "query"]
    typical_route = {p["name"]: _typical(p["kind"], pack, "", today) for p in route_p}
    typical_query = {
        p["name"]: _typical(p["kind"], pack, seed_value(p["name"], seeded), today) for p in query_p
    }
    dates = [p["name"] for p in query_p if p["kind"] == "datetime"]
    for later in dates[1:]:  # a range: later dates after the first one (today + 1)
        typical_query[later] = (today + timedelta(days=1)).isoformat()
    body = _body_cases(spec.body_model, pack, seeded, today) if spec.body_model else []
    typical_body_text = body[0][0] if body else None
    forms = _form_cases(spec.form_model, seeded, today) if spec.form_model else []
    typical_form = forms[0][0] if forms else {}
    path = _fill(spec.route, typical_route)
    # an action without a verb attribute answers every verb: its cases are GET requests
    verb = "GET" if spec.method == "ANY" else spec.method
    cases: list[Case] = [Case("typical", verb, path, dict(typical_query),
                              dict(typical_form), why="typical request",
                              json_body=typical_body_text)]  # fmt: skip
    n = 0

    def add(why: str, route_vals: dict[str, str] | None = None,
            query: dict[str, str] | None = None, body_text: str | None = None,
            form: dict[str, str] | None = None) -> None:  # fmt: skip
        nonlocal n
        n += 1
        cases.append(Case(
            f"c{n:02d}", verb, _fill(spec.route, route_vals or typical_route),
            query if query is not None else dict(typical_query),
            dict(form if form is not None else typical_form), why=why,
            json_body=body_text if body_text is not None else typical_body_text,
        ))  # fmt: skip

    for p in route_p:
        for v, why in pack.values(p["kind"], today)[1:]:
            add(f"route {p['name']}={v!r}: {why}", route_vals=typical_route | {p["name"]: v})
    for p in query_p:
        for v, why in pack.values(p["kind"], today, seed_value(p["name"], seeded))[1:]:
            add(f"{p['name']}={v!r}: {why}", query=typical_query | {p["name"]: v})
        missing = {k: v for k, v in typical_query.items() if k != p["name"]}
        add(f"{p['name']} missing (default {p['default']})", query=missing)
    for b in spec.input_bounds:
        var, _, num = b.split(" ")
        hit = [x for x in query_p + route_p if x["name"].lower() == var.lower()]
        if not hit:
            continue
        p = hit[0]
        step = "1" if p["kind"] == "int" else "0.01"
        above = str(round(float(num) + float(step), 2)).removesuffix(".0")
        for v, why in ((num, f"at {b}"), (above, f"just above {b}")):
            if p["source"] == "query":
                add(f"{p['name']}={v}: {why}", query=typical_query | {p["name"]: v})
            else:
                add(f"route {p['name']}={v}: {why}", route_vals=typical_route | {p["name"]: v})
    for text, why in body[1:]:
        add(f"body: {why}", body_text=text)
    for fields, why in forms[1:]:
        add(why, form=fields)
    if any(c.isupper() for c in spec.route):
        lower = Case("lower-path", verb, path.lower(), dict(typical_query),
                     dict(typical_form), why="route in lower case",
                     json_body=typical_body_text)  # fmt: skip
        cases.append(lower)
    if spec.antiforgery:
        cases = antiforgery.add_cases(spec, cases)
    for i, c in enumerate(cases):
        c.hidden = i % 3 == 2
    return cases


def connection_names(root: Path) -> list[str]:
    """Connection string names the code reads (GetConnectionString("X"))."""
    names: list[str] = []
    for p in sorted(root.rglob("*.cs")):
        if {"bin", "obj"} & set(p.relative_to(root).parts):
            continue
        names += _CONN_NAME.findall(p.read_text(encoding="utf-8", errors="replace"))
    return list(dict.fromkeys(names))


def database_name(root: Path, conn: str) -> str | None:
    """The database NAME (never the credentials) of connection string `conn` in appsettings."""
    for p in sorted(root.glob("appsettings*.json")):
        try:
            cs = json.loads(p.read_text(encoding="utf-8-sig")).get("ConnectionStrings") or {}
        except (json.JSONDecodeError, AttributeError):
            continue
        m = re.search(r"(?:Database|Initial Catalog)\s*=\s*([\w$-]+)", str(cs.get(conn, "")), re.I)
        if m:
            return m.group(1)
    return None
