"""C#/.NET adapter: Roslyn sidecar JSON -> common IR. Pure and deterministic.

The sidecar (infra/sidecars/roslyn) does the parsing and the semantic work: call targets
resolved to in-source methods, C# constants folded into SQL and URLs. This module only maps
those facts onto the same IR the PHP adapter emits, so tools and agents see one graph:

  File, Class, Function (one per overload: id "<Namespace>.<Type>::<Method>(<param types>)",
  name "<Namespace>.<Type>::<Method>", props.signature "<Method>(<param types>)"), Endpoint
  (attribute routes from Web API 2 / MVC 5 / ASP.NET Core, or conventional routes), DbTable,
  StoredProc; CONTAINS, CALLS (static, to the overload the compiler bound), EXPOSES,
  READS / WRITES, CALLS -> StoredProc; raw HTTP calls for the cross-repo linker.

A call the compiler could not bind (an argument's type needs a missing reference) goes to
the one overload that accepts its argument count ("arity"); if several do, it gets a
low-confidence CALLS edge to each ("ambiguous"), never one picked at random.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Any

from lma.adapters.common import (
    add_table_edge,
    emit_sql_text,
    endpoint_key,
    file_key,
    function_key,
    overload_key,
)
from lma.adapters.php.adapter import Dyn, Lit, Part, RawHttp
from lma.adapters.sql import PLACEHOLDER
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph, Node, NodeKind
from lma.ir.models import PropValue

VERB_ATTRS = {"HttpGet": "GET", "HttpPost": "POST", "HttpPut": "PUT", "HttpDelete": "DELETE",
              "HttpPatch": "PATCH"}  # fmt: skip
CONTROLLER_BASES = {"ApiController", "Controller", "ControllerBase", "AsyncController"}
NON_ACTION_ATTRS = {"NonAction", "ChildActionOnly"}
_CONSTRAINT = re.compile(r"\{(\*?)([A-Za-z_]\w*)(?::[^}]*)?\??\}")  # {id:int} / {id?} -> {id}


@dataclass
class DotnetRepoResult:
    graph: IRGraph
    http: list[RawHttp] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)


def _attr(attrs: list[dict[str, Any]], *names: str) -> dict[str, Any] | None:
    return next((a for a in attrs if a["name"] in names), None)


def _template(a: dict[str, Any] | None) -> str | None:
    if a is None:
        return None
    if a["args"]:
        return str(a["args"][0])
    return str(a["named"].get("template", "")) if "template" in a["named"] else ""


def _join_route(prefix: str | None, template: str | None) -> str:
    t = template or ""
    if t.startswith("~/"):
        path = t[1:]
    elif t.startswith("/"):
        path = t
    else:
        path = "/" + "/".join(x.strip("/") for x in (prefix, t) if x and x.strip("/"))
    return _CONSTRAINT.sub(lambda m: "{" + m.group(2) + "}", path) or "/"


def _routes(cls: dict[str, Any], m: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(verb, path, route_kind) for one action method; [] when it is not an action."""
    bases = {b.split("<", 1)[0].split(".")[-1] for b in cls["bases"]}
    name = cls["name"]
    # MVC / Web API need the name suffix AND a controller base (a custom BaseController too);
    # a WinForms "CatalogController" with no such base is not a web endpoint.
    attr_names = {a["name"] for a in cls["attributes"]}
    is_controller_base = any(b.endswith(("Controller", "ControllerBase")) for b in bases)
    if not (name.endswith("Controller") and (is_controller_base or "ApiController" in attr_names)):
        return []
    if not m["is_public"] or m["is_static"] or m["name"] == ".ctor":
        return []
    if _attr(m["attributes"], *NON_ACTION_ATTRS):
        return []
    ctrl = name.removesuffix("Controller")
    # [ActionName("Delete")] on DeleteConfirmed: the route uses the attribute's name
    action = _str_arg(_attr(m["attributes"], "ActionName")) or m["name"]
    is_api = (
        "ApiController" in bases
        or "ControllerBase" in bases
        or "ApiController" in {a["name"] for a in cls["attributes"]}
    )
    verb_attr = next((a for a in m["attributes"] if a["name"] in VERB_ATTRS), None)
    verb = VERB_ATTRS[verb_attr["name"]] if verb_attr else None
    if verb is None and is_api:
        verb = next((v for v in ("GET", "POST", "PUT", "DELETE", "PATCH")
                     if m["name"].upper().startswith(v)), None)  # fmt: skip
    prefix = _template(_attr(cls["attributes"], "RoutePrefix", "Route"))
    method_route = _template(_attr(m["attributes"], "Route"))
    if method_route is None and verb_attr is not None and verb_attr["args"]:
        method_route = str(verb_attr["args"][0])  # ASP.NET Core: [HttpGet("{id}")]
    if method_route is not None or prefix is not None:
        path = _join_route(prefix, method_route)
        kind = "attribute"
    elif is_api:
        path, kind = f"/api/{ctrl}", "conventional"  # Web API default: api/{controller}/{id}
    else:
        path, kind = f"/{ctrl}/{action}", "conventional"  # MVC: {controller}/{action}
    path = path.replace("[controller]", ctrl).replace("[action]", action)
    return [(verb or "ANY", path, kind)]


def _str_arg(a: dict[str, Any] | None, named: str = "") -> str | None:
    if a is None:
        return None
    if a["args"]:
        return str(a["args"][0])
    return str(a["named"][named]) if named and named in a["named"] else ""


def _route_facts(
    cls: dict[str, Any], m: dict[str, Any], path: str, kind: str
) -> dict[str, PropValue]:
    """Raw routing facts for one action, kept on its EXPOSES edge for delivery (YARP): the
    unnormalised attribute template (constraints, optional parameters), controller, action
    name ([ActionName]), area, MVC vs Web API, declared verbs. No route is computed here."""
    if kind not in ("attribute", "conventional"):
        return {"route_kind": kind}
    bases = {b.split("<", 1)[0].split(".")[-1] for b in cls["bases"]}
    cattrs = {a["name"] for a in cls["attributes"]}
    core = "ControllerBase" in bases or "ApiController" in cattrs
    api = core or "ApiController" in bases
    verbs = sorted({VERB_ATTRS[a["name"]] for a in m["attributes"] if a["name"] in VERB_ATTRS})
    for a in m["attributes"]:
        if a["name"] == "AcceptVerbs":  # ("GET", "POST") or HttpVerbs.Get | HttpVerbs.Post
            words = {w.upper() for v in a["args"] for w in re.findall(r"[A-Za-z]+", str(v))}
            verbs = sorted(set(verbs) | (words & set(VERB_ATTRS.values())))
    area_attr = _attr(cls["attributes"], "RouteArea", "Area")
    area = _str_arg(area_attr) or ""
    area_prefix = str(area_attr["named"].get("AreaPrefix", area)) if area_attr else ""
    if not area:
        parts = path.split("/")
        if "Areas" in parts and parts.index("Areas") + 1 < len(parts) - 1:
            area = parts[parts.index("Areas") + 1]
    prefix = _str_arg(_attr(cls["attributes"], "RoutePrefix"), "prefix")
    class_route = _str_arg(_attr(cls["attributes"], "Route"), "template")
    own = _str_arg(_attr(m["attributes"], "Route"), "template")
    verb_attr = next((a for a in m["attributes"] if a["name"] in VERB_ATTRS), None)
    if own is None and verb_attr is not None and verb_attr["args"]:
        own = str(verb_attr["args"][0])
    if core:  # ASP.NET Core: the controller's [Route] is a prefix of every action route
        prefix = class_route if prefix is None else prefix
    elif own is None:  # MVC 5 / Web API 2: the controller's [Route] is the actions' default
        own = class_route
    if api and not verbs:  # Web API convention: the verb is the action name's prefix
        verbs = [v for v in ("GET", "POST", "PUT", "DELETE", "PATCH")
                 if m["name"].upper().startswith(v)][:1]  # fmt: skip
    if core and own is None:
        own = "" if prefix is not None else None
    template = ""
    if own is not None:
        if own.startswith(("~/", "/")):
            template = "/" + own.lstrip("~/")
        else:
            template = "/" + "/".join(x.strip("/") for x in (area_prefix, prefix, own)
                                      if x and x.strip("/"))  # fmt: skip
    action = _str_arg(_attr(m["attributes"], "ActionName")) or m["name"]
    ctrl = cls["name"].removesuffix("Controller")
    template = template.replace("[controller]", ctrl).replace("[action]", action)
    return {
        "route_kind": kind,
        "controller": ctrl,
        "action": action,
        "area": area,
        "api": api,
        "framework": "aspnetcore" if core else "aspnet",
        "template": template,
        "verbs": verbs,
    }


PAGE_KINDS = {".aspx.cs": "page", ".ashx.cs": "handler", ".asmx.cs": "asmx", ".svc.cs": "wcf"}


def _page_routes(path: str, web_roots: list[str], cls: dict[str, Any], m: dict[str, Any],
                 wcf_ops: set[str]) -> list[tuple[str, str, str]]:  # fmt: skip
    """Classic file-based endpoints: Web Forms pages, .ashx handlers, ASMX and WCF .svc."""
    kind = next((k for suffix, k in PAGE_KINDS.items() if path.endswith(suffix)), None)
    if kind is None or m["name"] == ".ctor":
        return []
    root = max((r for r in web_roots if not r or path.startswith(r.rstrip("/") + "/")),
               key=len, default="")  # fmt: skip
    url = "/" + path[len(root) :].lstrip("/").removesuffix(".cs")
    attrs = {a["name"] for a in m["attributes"]}
    if kind == "page" and (m["name"] == "Page_Load" or m["parameters"] == ["sender", "e"]):
        return [("ANY", url, "page")]
    if kind == "handler" and m["name"] == "ProcessRequest":
        return [("ANY", url, "handler")]
    if kind == "asmx" and "WebMethod" in attrs:
        return [("POST", f"{url}/{m['name']}", "asmx")]
    # WCF: the [OperationContract] methods of the repo's [ServiceContract] interfaces
    if kind == "wcf" and m["name"] in wcf_ops and m["is_public"] and not m["is_static"]:
        return [("POST", f"{url}/{m['name']}", "wcf")]
    return []


def pluralize(name: str) -> str:
    """EF6 PluralizingTableNameConvention, simplified (Category -> Categories, Box -> Boxes)."""
    if name.endswith("y") and name[-2:-1] not in "aeiou":
        return name[:-1] + "ies"
    if name.endswith(("s", "x", "z", "ch", "sh")):
        return name + "es"
    return name + "s"


def _http_parts(url: str) -> list[Part]:
    parts: list[Part] = []
    for i, piece in enumerate(url.split(PLACEHOLDER)):
        if i:
            parts.append(Dyn("<runtime>"))
        if piece:
            parts.append(Lit(piece))
    return parts


def convert(
    repo: str,
    data: dict[str, Any],
    *,
    db: str = "default",
    commit_sha: str | None = None,
    content_hashes: dict[str, str] | None = None,
    web_roots: list[str] | None = None,
) -> DotnetRepoResult:
    g = IRGraph()
    res = DotnetRepoResult(graph=g)
    st = dict.fromkeys(("cs_files", "parse_errors", "types", "methods", "calls_resolved",
                        "calls_ambiguous", "calls_external", "routes", "sql_statements",
                        "sql_tables", "http_calls", "ef_usages"), 0)  # fmt: skip
    hashes = content_hashes or {}
    roots = list(web_roots or [""])
    # Entity Framework: entity -> table from ToTable("X") / [Table("X")]; usages resolved last
    ef_map: dict[str, tuple[str, str]] = {}
    ef_pending: list[tuple[str, dict[str, Any], Evidence]] = []
    wcf_ops = {m["name"] for f in data["files"] for t in f["types"] if t["kind"] == "interface"
               and _attr(t["attributes"], "ServiceContract")
               for m in t["methods"] if _attr(m["attributes"], "OperationContract")}  # fmt: skip
    for f in data["files"]:
        for t in f.get("ef_tables", []):
            ef_map.setdefault(t["entity"], (t["table"], "ToTable"))
        for t in f["types"]:
            table_attr = _attr(t["attributes"], "Table")
            if table_attr and table_attr["args"]:
                ef_map.setdefault(t["name"], (str(table_attr["args"][0]), "[Table]"))
    for f in data["files"]:
        path = f["path"]
        st["cs_files"] += 1
        st["parse_errors"] += f["parse_errors"]

        def ev(a: int, b: int | None = None, path: str = path) -> Evidence:
            return Evidence(repo=repo, path=path, line_start=a, line_end=b or a,
                            commit_sha=commit_sha)  # fmt: skip

        fnode = Node(kind=NodeKind.FILE, key=file_key(repo, path), name=posixpath.basename(path),
                     repo=repo, path=path, line_start=1, line_end=f["lines"],
                     content_hash=hashes.get(path), commit_sha=commit_sha,
                     props={"language": "csharp", "parse_errors": f["parse_errors"]})  # fmt: skip
        g.add_node(fnode)
        for t in f["types"]:
            st["types"] += 1
            qtype = f"{t['namespace']}.{t['name']}" if t["namespace"] else t["name"]
            cnode = Node(kind=NodeKind.CLASS, key=f"{repo}:{qtype}", name=qtype, repo=repo,
                         path=path, line_start=t["line_start"], line_end=t["line_end"],
                         commit_sha=commit_sha,
                         props={"type_kind": t["kind"], "bases": t["bases"]})  # fmt: skip
            g.add_node(cnode)
            g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=fnode.uid, dst=cnode.uid))
            for m in t["methods"]:
                st["methods"] += 1
                qname = f"{qtype}::{m['name']}"
                fn = Node(kind=NodeKind.FUNCTION,
                          key=overload_key(repo, qtype, m["signature"]), name=qname,
                          repo=repo, path=path, line_start=m["line_start"],
                          line_end=m["line_end"], commit_sha=commit_sha,
                          props={"language": "csharp", "signature": m["signature"],
                                 "parameters": m["parameters"],
                                 "external_calls": m["external_calls"]})  # fmt: skip
                fn = g.add_node(fn)
                g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=cnode.uid, dst=fn.uid))
                for c in m["calls"]:  # semantic model: targets are in this repo's source
                    st["calls_resolved"] += 1
                    _add_call(g, fn.uid, repo, c, ev(c["line"]), st)
                st["calls_external"] += len(m["external_calls"])
                for q in m["sql"]:
                    st["sql_statements"] += 1
                    st["sql_tables"] += emit_sql_text(g, db, fn.uid, q["text"], q["literal"],
                                                      ev(q["line"]))  # fmt: skip
                for u in m.get("ef", []):
                    st["ef_usages"] += 1
                    ef_pending.append((fn.uid, u, ev(u["line"])))
                for h in m["http"]:
                    st["http_calls"] += 1
                    res.http.append(RawHttp(caller=fn.uid, parts=_http_parts(h["url"]),
                                            raw=h["url"], method=h["method"],
                                            evidence=ev(h["line"])))  # fmt: skip
                routes = _routes(t, m) + _page_routes(path, roots, t, m, wcf_ops)
                for verb, route_path, kind in routes:
                    st["routes"] += 1
                    route = f"{verb} {route_path}"
                    ep = Node(kind=NodeKind.ENDPOINT, key=endpoint_key(repo, route), name=route,
                              repo=repo, path=path, line_start=m["line_start"],
                              line_end=m["line_end"], commit_sha=commit_sha,
                              confidence=Confidence.DYNAMIC if kind == "conventional"
                              else Confidence.STATIC,
                              props={"endpoint_kind": "http", "method": verb,
                                     "route_kind": kind})  # fmt: skip
                    g.add_node(ep)
                    g.add_edge(Edge(kind=EdgeKind.EXPOSES, src=fn.uid, dst=ep.uid,
                                    evidence=ev(m["line_start"]),
                                    props=_route_facts(t, m, path, kind)))  # fmt: skip
    for caller, u, evidence in ef_pending:
        table, mapping = ef_map.get(u["entity"], (pluralize(u["entity"]), "convention"))
        conf = Confidence.DYNAMIC if mapping == "convention" else Confidence.STATIC
        props: dict[str, PropValue] = {"via": "entity_framework", "entity": u["entity"],
                                       "mapping": mapping}  # fmt: skip
        add_table_edge(g, db, caller, table.lower(), u["access"], evidence, conf, props)
        st["sql_tables"] += 1
    # drop CALLS to methods the sidecar resolved but that have no node (e.g. partial classes
    # split oddly): keep the graph closed, count them as external instead
    for key, e in list(g.edges.items()):
        if e.kind == EdgeKind.CALLS and e.dst.startswith("Function:") and e.dst not in g.nodes:
            del g.edges[key]
            st["calls_resolved"] -= 1
            st["calls_external"] += 1
    _mark_overloads(g, repo)
    res.stats = st
    return res


def _add_call(
    g: IRGraph, src: str, repo: str, c: dict[str, Any], evidence: Evidence, st: dict[str, int]
) -> None:
    """CALLS to the overload the compiler bound; to each candidate when it could not choose."""
    if c.get("target"):
        props: dict[str, PropValue] = {}
        if c.get("binding", "bound") != "bound":
            props["binding"] = str(c["binding"])  # "arity": the only overload that fits
        dst = f"Function:{function_key(repo, c['target'])}"
        e = g.add_edge(Edge(kind=EdgeKind.CALLS, src=src, dst=dst, evidence=evidence, props=props))
        if e.props.get("binding") == "ambiguous" or (e.props.get("binding") and not props):
            # the same edge is firmer at another call site: keep the firmest binding
            e.props.pop("candidates", None)
            e.props.pop("binding")
            e.props.update(props)
        return
    cands = [str(x) for x in c.get("candidates") or []]
    st["calls_ambiguous"] += 1
    for target in cands:
        dst = f"Function:{function_key(repo, target)}"
        g.add_edge(Edge(kind=EdgeKind.CALLS, src=src, dst=dst, confidence=Confidence.DYNAMIC,
                        evidence=evidence,
                        props={"binding": "ambiguous", "candidates": len(cands)}))  # fmt: skip


def _mark_overloads(g: IRGraph, repo: str) -> None:
    """props.overloads = how many overloads share the node's name (only when more than one)."""
    groups: dict[str, list[Node]] = {}
    for n in g.by_kind(NodeKind.FUNCTION):
        if n.repo == repo:
            groups.setdefault(n.name, []).append(n)
    for nodes in groups.values():
        if len(nodes) > 1:
            for n in nodes:
                n.props["overloads"] = len(nodes)
