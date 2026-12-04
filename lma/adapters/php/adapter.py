"""PHP adapter (tree-sitter-php). Pure and deterministic: bytes in, facts out. No LLM.

Emits, per file:
  * graph fragment: File, Function (incl. "<path>#main" for top-level code), Class,
    Endpoint (file-as-endpoint and $_GET dispatch), DbTable, ConfigKey nodes and
    CONTAINS / READS / WRITES / EXPOSES / USES_CONFIG edges;
  * raw facts that need repo-wide context, resolved later in lma.graph.resolve:
    calls, includes, HTTP client calls, dispatch handlers, constant definitions.
"""

from __future__ import annotations

import hashlib
import posixpath
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Literal

import tree_sitter_php as tsp
from tree_sitter import Language, Node, Parser

from lma.adapters.sql import PLACEHOLDER, analyse_query, looks_like_sql
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph
from lma.ir import Node as IRNode
from lma.ir import NodeKind as K

PHP_LANGUAGE = Language(tsp.language_php())

SUPERGLOBAL_INPUT = {"_GET", "_POST", "_REQUEST", "_COOKIE", "_FILES"}
STATE_GLOBALS = {"_SESSION": "session", "GLOBALS": "global"}
DEPRECATED_PREFIXES = ("mysql_", "ereg")
DEPRECATED_NAMES = {"split", "spliti", "each", "create_function", "set_magic_quotes_runtime"}
LIBRARY_DIRS = {"lib", "libs", "inc", "include", "includes", "classes", "src", "vendor"}
CLI_DIRS = {"cron", "crons", "cli", "bin", "scripts", "jobs"}
_PROC_CALL = re.compile(r"^\s*(?:CALL|EXEC(?:UTE)?)\s+`?([A-Za-z_][\w.]*)`?", re.IGNORECASE)
WEB_ROOT_DIRS = {"public", "public_html", "htdocs", "www", "web", "httpdocs"}
URL_ENV_HINT = re.compile(r"URL|HOST|API|ENDPOINT|BASE|SERVICE", re.IGNORECASE)
INCLUDE_TYPES = {
    "include_expression",
    "include_once_expression",
    "require_expression",
    "require_once_expression",
}
CLASS_TYPES = {
    "class_declaration",
    "interface_declaration",
    "trait_declaration",
    "enum_declaration",
}
STRINGISH = {"string", "encapsed_string", "heredoc", "nowdoc", "binary_expression"}


# --- evaluated string expressions ---------------------------------------------------------


@dataclass(frozen=True)
class Lit:
    text: str


@dataclass(frozen=True)
class Const:
    name: str


@dataclass(frozen=True)
class Env:
    name: str


@dataclass(frozen=True)
class FileDir:
    """__DIR__ / dirname(__FILE__), plus `up` extra dirname() levels."""

    up: int = 0


@dataclass(frozen=True)
class _FileSelf:
    pass


@dataclass(frozen=True)
class Dyn:
    raw: str


Part = Lit | Const | Env | FileDir | Dyn | _FileSelf


def render(parts: list[Part], placeholder: str = PLACEHOLDER) -> str:
    return "".join(p.text if isinstance(p, Lit) else placeholder for p in parts)


def is_fully_literal(parts: list[Part]) -> bool:
    return all(isinstance(p, Lit) for p in parts)


# --- raw facts ----------------------------------------------------------------------------

CallKind = Literal["function", "static", "this", "method", "new", "dynamic"]


@dataclass
class RawCall:
    caller: str
    kind: CallKind
    name: str
    cls: str | None
    evidence: Evidence


@dataclass
class RawInclude:
    file_uid: str
    parts: list[Part]
    raw: str
    evidence: Evidence


@dataclass
class RawHttp:
    caller: str
    parts: list[Part]
    raw: str
    method: str
    evidence: Evidence


@dataclass
class RawDispatch:
    endpoint_uid: str
    callees: list[str]
    evidence: Evidence


@dataclass
class RawSql:
    """A query (or a table-helper call) that uses constants: resolved once the repo's
    constants are known, e.g. `"select ... from " . TABLE_PRODUCTS`."""

    caller: str
    parts: list[Part]
    evidence: Evidence
    helper: str | None = None  # table-helper function name (first arg = table)
    access: str = "W"  # helper access: R | W


@dataclass
class ConstDef:
    name: str
    value: str | None
    evidence: Evidence
    parts: list[Part] = field(default_factory=list)  # e.g. [Const(DIR_WS_INCLUDES), Lit('x/')]


@dataclass
class PhpFileResult:
    repo: str
    path: str
    graph: IRGraph
    file_uid: str
    main_uid: str
    calls: list[RawCall] = field(default_factory=list)
    includes: list[RawInclude] = field(default_factory=list)
    http: list[RawHttp] = field(default_factory=list)
    dispatch: list[RawDispatch] = field(default_factory=list)
    constants: list[ConstDef] = field(default_factory=list)
    sql: list[RawSql] = field(default_factory=list)
    is_web_entry: bool = False
    is_cli_script: bool = False
    parse_errors: int = 0


# --- id helpers (shared with resolver / linker) --------------------------------------------


def function_key(repo: str, qname: str) -> str:
    return f"{repo}:{qname}"


def main_key(repo: str, path: str) -> str:
    return f"{repo}:{path}#main"


def file_key(repo: str, path: str) -> str:
    return f"{repo}:{path}"


def table_key(db: str, table: str) -> str:
    return f"{db}:{table}"


def endpoint_key(repo: str, route: str) -> str:
    return f"{repo}:{route}"


def web_route_path(path: str) -> str:
    parts = path.split("/")
    if len(parts) > 1 and parts[0].lower() in WEB_ROOT_DIRS:
        parts = parts[1:]
    return "/" + "/".join(parts)


# --- adapter ------------------------------------------------------------------------------


@dataclass
class _Scope:
    func_uid: str
    cls: str | None
    is_main: bool
    curl_post: bool = False
    custom_method: str | None = None
    http_idx: list[int] = field(default_factory=list)
    request_vars: dict[str, str] = field(default_factory=dict)
    inputs: set[str] = field(default_factory=set)


class _FileParser:
    def __init__(
        self,
        repo: str,
        path: str,
        src: bytes,
        content_hash: str,
        commit_sha: str | None,
        db: str,
        is_third_party: bool,
        is_generated: bool,
        table_helpers: Mapping[str, str] | None = None,
    ) -> None:
        self.repo, self.path, self.src = repo, path, src
        self.table_helpers = {k.lower(): v for k, v in (table_helpers or {}).items()}
        self.commit_sha, self.db = commit_sha, db
        self.namespace = ""
        self.g = IRGraph()
        self.has_html = False
        self.web_signal = False
        self.cli_signal = False
        self.deprecated: set[str] = set()
        self.errors = 0
        lines = src.count(b"\n") + 1
        file_node = IRNode(
            kind=K.FILE,
            key=file_key(repo, path),
            name=posixpath.basename(path),
            repo=repo,
            path=path,
            line_start=1,
            line_end=lines,
            content_hash=content_hash,
            commit_sha=commit_sha,
            props={
                "language": "php",
                "is_third_party": is_third_party,
                "is_generated": is_generated,
            },
        )
        main = IRNode(
            kind=K.FUNCTION,
            key=main_key(repo, path),
            name=f"{path}#main",
            repo=repo,
            path=path,
            line_start=1,
            line_end=lines,
            commit_sha=commit_sha,
            props={"is_file_main": True},
        )
        self.g.add_node(file_node)
        self.g.add_node(main)
        self.g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=file_node.uid, dst=main.uid))
        self.result = PhpFileResult(
            repo=repo, path=path, graph=self.g, file_uid=file_node.uid, main_uid=main.uid
        )

    # -- small helpers --
    def text(self, n: Node) -> str:
        return self.src[n.start_byte : n.end_byte].decode("utf-8", errors="replace")

    def ev(self, n: Node) -> Evidence:
        return Evidence(
            repo=self.repo,
            path=self.path,
            line_start=n.start_point[0] + 1,
            line_end=n.end_point[0] + 1,
            commit_sha=self.commit_sha,
        )

    def string_value(self, n: Node) -> str:
        out: list[str] = []
        for c in n.children:
            if c.type == "string_content":
                out.append(self.text(c))
            elif c.type == "escape_sequence":
                out.append(_unescape(self.text(c)))
        return "".join(out)

    def eval_parts(self, n: Node) -> list[Part]:
        t = n.type
        if t in ("string", "nowdoc"):
            if t == "nowdoc":
                body = n.child_by_field_name("value")
                return [Lit(self.text(body) if body else "")]
            return [Lit(self.string_value(n))]
        if t in ("encapsed_string", "heredoc", "heredoc_body"):
            parts: list[Part] = []
            for c in n.children:
                if c.type == "string_content":
                    parts.append(Lit(self.text(c)))
                elif c.type == "escape_sequence":
                    parts.append(Lit(_unescape(self.text(c))))
                elif c.type == "heredoc_body":
                    parts.extend(self.eval_parts(c))
                elif c.is_named and c.type not in ("heredoc_start", "heredoc_end"):
                    parts.append(Dyn(self.text(c)))
            return _merge(parts)
        if t == "binary_expression" and self._is_concat(n):
            left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
            if left is None or right is None:
                return [Dyn(self.text(n))]
            return _merge(self.eval_parts(left) + self.eval_parts(right))
        if t == "parenthesized_expression" and n.named_child_count == 1:
            inner = n.named_children[0]
            return self.eval_parts(inner)
        if t in ("name", "qualified_name"):
            name = self.text(n)
            if name == "__DIR__":
                return [FileDir(0)]
            if name == "__FILE__":
                return [_FileSelf()]
            return [Const(name)]
        if t == "function_call_expression":
            fn = n.child_by_field_name("function")
            args = self.call_args(n)
            fname = self.text(fn).lower() if fn is not None else ""
            if fname == "dirname" and args:
                inner_parts = self.eval_parts(args[0])
                if inner_parts == [_FileSelf()]:
                    return [FileDir(0)]
                if len(inner_parts) == 1 and isinstance(inner_parts[0], FileDir):
                    return [FileDir(inner_parts[0].up + 1)]
            if fname == "getenv" and args and args[0].type == "string":
                return [Env(self.string_value(args[0]))]
        return [Dyn(self.text(n))]

    def _is_concat(self, n: Node) -> bool:
        op = n.child_by_field_name("operator")
        return op is not None and self.text(op) == "."

    def call_args(self, call: Node) -> list[Node]:
        args = call.child_by_field_name("arguments")
        if args is None:
            return []
        out = []
        for a in args.named_children:
            if a.type == "argument" and a.named_child_count:
                out.append(a.named_children[-1])
            elif a.type != "comment":
                out.append(a)
        return out

    # -- node creation --
    def add_function(self, n: Node, qname: str, cls_uid: str | None) -> str:
        body = n.child_by_field_name("body")
        node = IRNode(
            kind=K.FUNCTION,
            key=function_key(self.repo, qname),
            name=qname,
            repo=self.repo,
            path=self.path,
            line_start=n.start_point[0] + 1,
            line_end=n.end_point[0] + 1,
            content_hash=hashlib.sha256(self.src[n.start_byte : n.end_byte]).hexdigest(),
            commit_sha=self.commit_sha,
            props={"body_hash": self.body_hash(body) if body is not None else None},
        )
        self.g.add_node(node)
        parent = cls_uid or self.result.file_uid
        self.g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=parent, dst=node.uid))
        return node.uid

    def body_hash(self, n: Node) -> str:
        """Whitespace/comment-insensitive hash of a body, for clone detection (#3)."""
        h = hashlib.sha256()
        for leaf in _leaves(n):
            if leaf.type != "comment":
                h.update(self.src[leaf.start_byte : leaf.end_byte])
                h.update(b"\x00")
        return h.hexdigest()

    def config_key(self, scope: _Scope, kind: str, name: str, n: Node, access: str) -> None:
        key = f"{self.repo}:{kind}:{name}" if kind != "env" else f"env:{name}"
        node = IRNode(
            kind=K.CONFIG_KEY,
            key=key,
            name=name,
            repo=self.repo if kind != "env" else None,
            props={"config_kind": kind},
        )
        self.g.add_node(node)
        self.g.add_edge(
            Edge(
                kind=EdgeKind.USES_CONFIG,
                src=scope.func_uid,
                dst=node.uid,
                evidence=self.ev(n),
                props={"access": access},
            )
        )

    # -- walk --
    def walk(self, n: Node, scope: _Scope) -> None:
        t = n.type
        if t == "ERROR" or n.is_missing:
            self.errors += 1
        if t == "namespace_definition":
            name = n.child_by_field_name("name")
            self.namespace = (self.text(name) + "\\") if name is not None else ""
            body = n.child_by_field_name("body")
            if body is not None:
                self.walk(body, scope)
            return
        if t == "function_definition":
            name_node = n.child_by_field_name("name")
            if name_node is None:
                return
            fuid = self.add_function(n, self.namespace + self.text(name_node), None)
            self.walk_body(n, _Scope(func_uid=fuid, cls=None, is_main=False))
            return
        if t in CLASS_TYPES:
            self.walk_class(n)
            return
        if (
            t in STRINGISH
            and not self._inside_concat(n)
            and (t != "binary_expression" or self._is_concat(n))
        ):
            self.maybe_sql(n, scope)
        if t == "function_call_expression":
            self.on_function_call(n, scope)
        elif t == "scoped_call_expression":
            self.on_scoped_call(n, scope)
        elif t == "member_call_expression":
            self.on_member_call(n, scope)
        elif t == "object_creation_expression":
            cls = next((c for c in n.named_children if c.type in ("name", "qualified_name")), None)
            if cls is not None:
                self.add_call(scope, "new", "__construct", self.text(cls).lstrip("\\"), n)
        elif t in INCLUDE_TYPES:
            self.on_include(n)
            return
        elif t == "subscript_expression":
            self.on_subscript(n, scope)
        elif t == "variable_name" and self.text(n) == "$argv":
            self.cli_signal = True
        elif t == "text_interpolation":
            if any(c.type == "text" and self.text(c).strip() for c in n.children):
                self.has_html = True
                self.web_signal = True
        elif t in ("echo_statement", "print_intrinsic") and scope.is_main:
            self.web_signal = True
        elif t == "assignment_expression":
            self.on_assignment(n, scope)
        elif t == "switch_statement":
            self.on_switch(n, scope)
        for c in n.children:
            self.walk(c, scope)

    def walk_body(self, fn: Node, scope: _Scope) -> None:
        body = fn.child_by_field_name("body")
        if body is not None:
            self.walk(body, scope)
        self.finish_scope(scope)

    def walk_class(self, n: Node) -> None:
        name_node = n.child_by_field_name("name")
        if name_node is None:
            return
        cname = self.namespace + self.text(name_node)
        cls = IRNode(
            kind=K.CLASS,
            key=f"{self.repo}:{cname}",
            name=cname,
            repo=self.repo,
            path=self.path,
            line_start=n.start_point[0] + 1,
            line_end=n.end_point[0] + 1,
            commit_sha=self.commit_sha,
        )
        self.g.add_node(cls)
        self.g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=self.result.file_uid, dst=cls.uid))
        body = n.child_by_field_name("body")
        if body is None:
            return
        for m in body.named_children:
            if m.type != "method_declaration":
                continue
            mname = m.child_by_field_name("name")
            if mname is None:
                continue
            if self.text(mname).lower() in ("__call", "__callstatic", "__get", "__set"):
                cls.props["has_magic_methods"] = True
            fuid = self.add_function(m, f"{cname}::{self.text(mname)}", cls.uid)
            self.walk_body(m, _Scope(func_uid=fuid, cls=cname, is_main=False))

    def finish_scope(self, scope: _Scope) -> None:
        method = scope.custom_method or ("POST" if scope.curl_post else None)
        if method:
            for i in scope.http_idx:
                self.result.http[i].method = method
        if scope.inputs:
            fn = self.g.nodes[scope.func_uid]
            fn.props["request_inputs"] = sorted(scope.inputs)

    def _inside_concat(self, n: Node) -> bool:
        p = n.parent
        return p is not None and p.type == "binary_expression" and self._is_concat(p)

    # -- handlers --
    def add_call(self, scope: _Scope, kind: CallKind, name: str, cls: str | None, n: Node) -> None:
        self.result.calls.append(RawCall(scope.func_uid, kind, name, cls, self.ev(n)))

    def on_function_call(self, n: Node, scope: _Scope) -> None:
        fn = n.child_by_field_name("function")
        if fn is None:
            return
        if fn.type not in ("name", "qualified_name"):
            self.add_call(scope, "dynamic", self.text(fn), None, n)
            return
        name = self.text(fn).lstrip("\\")
        lname = name.lower()
        args = self.call_args(n)
        if lname.startswith(DEPRECATED_PREFIXES) or lname in DEPRECATED_NAMES:
            self.deprecated.add(lname)
        if lname == "define" and len(args) >= 2 and args[0].type == "string":
            cname = self.string_value(args[0])
            vparts = self.eval_parts(args[1])
            value = render(vparts) if is_fully_literal(vparts) else None
            if value is None and args[1].type in ("integer", "float", "boolean"):
                value = self.text(args[1])
            self.result.constants.append(ConstDef(cname, value, self.ev(n), vparts))
            node = IRNode(
                kind=K.CONFIG_KEY,
                key=f"{self.repo}:const:{cname}",
                name=cname,
                repo=self.repo,
                path=self.path,
                line_start=n.start_point[0] + 1,
                line_end=n.end_point[0] + 1,
                props={"config_kind": "const", "value": value},
            )
            self.g.add_node(node)
            return
        if lname in self.table_helpers and args:
            access = self.table_helpers[lname]
            raw = RawSql(scope.func_uid, self.eval_parts(args[0]), self.ev(n), lname, access)
            self.result.sql.append(raw)
        if lname == "getenv" and args and args[0].type == "string":
            self.config_key(scope, "env", self.string_value(args[0]), n, "read")
        elif lname == "curl_init" and args:
            self.add_http(scope, args[0], n)
        elif lname == "curl_setopt" and len(args) >= 3:
            opt = self.text(args[1])
            if opt == "CURLOPT_URL":
                self.add_http(scope, args[2], n)
            elif opt == "CURLOPT_POST":
                scope.curl_post = True
            elif opt == "CURLOPT_CUSTOMREQUEST" and args[2].type == "string":
                scope.custom_method = self.string_value(args[2]).upper()
        elif lname in ("file_get_contents", "fopen") and args:
            parts = self.eval_parts(args[0])
            if _probably_url(parts):
                self.add_http(scope, args[0], n, parts)
        elif lname == "header" and scope.is_main:
            self.web_signal = True
        elif lname == "php_sapi_name":
            self.cli_signal = True
        elif lname in ("call_user_func", "call_user_func_array") and args:
            if args[0].type == "string":
                self.result.calls.append(
                    RawCall(
                        scope.func_uid, "function", self.string_value(args[0]), None, self.ev(n)
                    )
                )
            else:
                self.add_call(scope, "dynamic", self.text(n), None, n)
            return
        self.add_call(scope, "function", name, None, n)

    def on_scoped_call(self, n: Node, scope: _Scope) -> None:
        sc, name = n.child_by_field_name("scope"), n.child_by_field_name("name")
        if sc is None or name is None:
            return
        if name.type != "name":
            self.add_call(scope, "dynamic", self.text(n), None, n)
            return
        rel = self.text(sc).lower()
        if rel in ("self", "static"):
            self.add_call(scope, "static", self.text(name), scope.cls, n)
        elif rel == "parent":
            self.add_call(scope, "method", self.text(name), None, n)
        else:
            self.add_call(scope, "static", self.text(name), self.text(sc).lstrip("\\"), n)

    def on_member_call(self, n: Node, scope: _Scope) -> None:
        obj, name = n.child_by_field_name("object"), n.child_by_field_name("name")
        if obj is None or name is None:
            return
        if name.type != "name":
            self.add_call(scope, "dynamic", self.text(n), None, n)
        elif self.text(obj) == "$this" and scope.cls:
            self.add_call(scope, "this", self.text(name), scope.cls, n)
        else:
            self.add_call(scope, "method", self.text(name), None, n)

    def add_http(
        self, scope: _Scope, arg: Node, call: Node, parts: list[Part] | None = None
    ) -> None:
        parts = parts if parts is not None else self.eval_parts(arg)
        scope.http_idx.append(len(self.result.http))
        self.result.http.append(
            RawHttp(scope.func_uid, parts, self.text(arg), "GET", self.ev(call))
        )

    def on_include(self, n: Node) -> None:
        target = n.named_children[0] if n.named_child_count else None
        if target is None:
            return
        self.result.includes.append(
            RawInclude(self.result.file_uid, self.eval_parts(target), self.text(target), self.ev(n))
        )

    def on_subscript(self, n: Node, scope: _Scope) -> None:
        if n.named_child_count < 2 or n.named_children[0].type != "variable_name":
            return
        var = self.text(n.named_children[0]).lstrip("$")
        key_node = n.named_children[1]
        key = self.string_value(key_node) if key_node.type == "string" else None
        if var in SUPERGLOBAL_INPUT:
            if scope.is_main:
                self.web_signal = True
            if key:
                scope.inputs.add(f"{var.lstrip('_')}:{key}")
        elif var == "_SERVER":
            if key == "argv":
                self.cli_signal = True
            elif scope.is_main:
                self.web_signal = True
        elif var in STATE_GLOBALS and key:
            p = n.parent
            is_write = (
                p is not None
                and p.type in ("assignment_expression", "augmented_assignment_expression")
                and p.child_by_field_name("left") == n
            ) or (p is not None and p.type == "unset_statement")
            self.config_key(scope, STATE_GLOBALS[var], key, n, "write" if is_write else "read")
        elif var == "_ENV" and key:
            self.config_key(scope, "env", key, n, "read")

    def on_assignment(self, n: Node, scope: _Scope) -> None:
        left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
        if left is None or right is None or left.type != "variable_name":
            return
        subs = [right] if right.type == "subscript_expression" else []
        for sub in subs + list(_descendants(right, "subscript_expression")):
            if sub.named_child_count >= 2 and sub.named_children[1].type == "string":
                var = self.text(sub.named_children[0]).lstrip("$")
                if var in SUPERGLOBAL_INPUT:
                    scope.request_vars[self.text(left)] = self.string_value(sub.named_children[1])
                    return

    def on_switch(self, n: Node, scope: _Scope) -> None:
        cond, body = n.child_by_field_name("condition"), n.child_by_field_name("body")
        if cond is None or body is None:
            return
        inner = cond.named_children[0] if cond.named_child_count else cond
        param: str | None = None
        if inner.type == "subscript_expression" and inner.named_child_count >= 2:
            var = self.text(inner.named_children[0]).lstrip("$")
            if var in SUPERGLOBAL_INPUT and inner.named_children[1].type == "string":
                param = self.string_value(inner.named_children[1])
        elif inner.type == "variable_name":
            param = scope.request_vars.get(self.text(inner))
        if param is None:
            return
        pending: list[tuple[str, Node]] = []
        for case in body.named_children:
            if case.type not in ("case_statement", "default_statement"):
                continue
            value = case.child_by_field_name("value")
            stmts = [c for c in case.named_children if c != value and c.type != "comment"]
            if case.type == "case_statement" and value is not None and value.type == "string":
                pending.append((self.string_value(value), case))
            if not stmts:
                continue
            callees = [
                self.text(f).lstrip("\\")
                for s in stmts
                for call in _descendants(s, "function_call_expression")
                if (f := call.child_by_field_name("function")) is not None
                and f.type in ("name", "qualified_name")
            ]
            for val, case_node in pending:
                route = f"ANY {web_route_path(self.path)}?{param}={val}"
                ep = IRNode(
                    kind=K.ENDPOINT,
                    key=endpoint_key(self.repo, route),
                    name=route,
                    repo=self.repo,
                    path=self.path,
                    line_start=case_node.start_point[0] + 1,
                    line_end=case.end_point[0] + 1,
                    commit_sha=self.commit_sha,
                    props={"endpoint_kind": "http", "method": "ANY", "dispatch_param": param},
                )
                self.g.add_node(ep)
                self.result.dispatch.append(RawDispatch(ep.uid, callees, self.ev(case_node)))
            pending = []

    def maybe_sql(self, n: Node, scope: _Scope) -> None:
        parts = self.eval_parts(n)
        if not parts or not isinstance(parts[0], Lit):
            return
        if any(isinstance(p, Const) for p in parts):
            # table names often live in constants defined in another file: resolve later
            if looks_like_sql(render(parts)) or _PROC_CALL.match(render(parts)):
                self.result.sql.append(RawSql(scope.func_uid, parts, self.ev(n)))
            return
        emit_sql(self.g, self.db, scope.func_uid, parts, self.ev(n))

    # -- finalise --
    def finish(self, root: Node) -> PhpFileResult:
        res = self.result
        res.parse_errors = self.errors
        top_dir = self.path.split("/")[0].lower() if "/" in self.path else ""
        dirs = {d.lower() for d in self.path.split("/")[:-1]}
        res.is_cli_script = self.cli_signal or top_dir in CLI_DIRS
        res.is_web_entry = self.web_signal and not res.is_cli_script and not (dirs & LIBRARY_DIRS)
        f = self.g.nodes[res.file_uid]
        f.props.update(
            {
                "has_inline_html": self.has_html,
                "deprecated_apis": sorted(self.deprecated),
                "is_web_entry": res.is_web_entry,
                "is_cli_script": res.is_cli_script,
                "parse_errors": self.errors,
            }
        )
        if res.is_web_entry:
            route = f"ANY {web_route_path(self.path)}"
            ep = IRNode(
                kind=K.ENDPOINT,
                key=endpoint_key(self.repo, route),
                name=route,
                repo=self.repo,
                path=self.path,
                line_start=1,
                line_end=root.end_point[0] + 1,
                commit_sha=self.commit_sha,
                props={"endpoint_kind": "http", "method": "ANY"},
            )
            self.g.add_node(ep)
            self.g.add_edge(Edge(kind=EdgeKind.EXPOSES, src=res.main_uid, dst=ep.uid))
        return res


def emit_sql(g: IRGraph, db: str, caller: str, parts: list[Part], evidence: Evidence) -> int:
    """READS/WRITES (or CALLS for `CALL proc`) edges for one query. Returns edges added."""
    sql = render(parts)
    call = _PROC_CALL.match(sql)
    if call:
        proc = IRNode(
            kind=K.STORED_PROC,
            key=f"{db}:{call.group(1).lower()}",
            name=call.group(1).lower(),
            props={"db": db},
        )
        g.add_node(proc)
        g.add_edge(Edge(kind=EdgeKind.CALLS, src=caller, dst=proc.uid, evidence=evidence,
                        props={"via": "sql CALL"}))  # fmt: skip
        return 1
    if not looks_like_sql(sql):
        return 0
    analysis = analyse_query(sql)
    literal = is_fully_literal(parts)
    added = 0
    for ta in analysis.tables:
        if ta.dynamic:
            continue  # table name itself unknown: surfaced via the function's props
        add_table_edge(g, db, caller, ta.table, ta.access, evidence,
                       Confidence.STATIC if analysis.parsed else Confidence.DYNAMIC,
                       {"sql_literal": literal})  # fmt: skip
        added += 1
    if any(ta.dynamic for ta in analysis.tables) and caller in g.nodes:
        g.nodes[caller].props["dynamic_table_sql"] = True
    return added


def add_table_edge(
    g: IRGraph,
    db: str,
    caller: str,
    table: str,
    access: str,
    evidence: Evidence,
    confidence: Confidence,
    props: dict[str, str | int | float | bool | list[str] | None],
) -> None:
    node = IRNode(kind=K.DB_TABLE, key=table_key(db, table), name=table, props={"db": db})
    g.add_node(node)
    g.add_edge(
        Edge(
            kind=EdgeKind.WRITES if access == "W" else EdgeKind.READS,
            src=caller,
            dst=node.uid,
            confidence=confidence,
            evidence=evidence,
            props=dict(props),
        )
    )


def _unescape(esc: str) -> str:
    simple = {"\\n": "\n", "\\t": "\t", "\\r": "\r"}
    if esc in simple:
        return simple[esc]
    return esc[1:] if len(esc) == 2 else esc


def _merge(parts: list[Part]) -> list[Part]:
    out: list[Part] = []
    for p in parts:
        if isinstance(p, Lit) and out and isinstance(out[-1], Lit):
            out[-1] = Lit(out[-1].text + p.text)
        else:
            out.append(p)
    return out


def _probably_url(parts: list[Part]) -> bool:
    if not parts:
        return False
    first = parts[0]
    if isinstance(first, Lit):
        return first.text.lower().startswith(("http://", "https://"))
    if isinstance(first, Const):
        return True  # linker checks the constant's value
    if isinstance(first, Env):
        return bool(URL_ENV_HINT.search(first.name))
    return False


def _leaves(n: Node) -> Iterator[Node]:
    if n.child_count == 0:
        yield n
    for c in n.children:
        yield from _leaves(c)


def _descendants(n: Node, node_type: str) -> Iterator[Node]:
    for c in n.children:
        if c.type == node_type:
            yield c
        yield from _descendants(c, node_type)


def parse_php(
    repo: str,
    path: str,
    src: bytes,
    *,
    content_hash: str = "",
    commit_sha: str | None = None,
    db: str = "default",
    is_third_party: bool = False,
    is_generated: bool = False,
    table_helpers: Mapping[str, str] | None = None,
) -> PhpFileResult:
    parser = Parser(PHP_LANGUAGE)
    tree = parser.parse(src)
    legacy: list[str] = []
    if tree.root_node.has_error and _CURLY_OFFSET.search(src):
        # PHP <= 7.3 `$s{$i}` string offsets (removed in PHP 8) break the grammar. Same-length
        # rewrite to `$s[$i]` keeps every line/column; kept only if it removes errors.
        shimmed = _CURLY_OFFSET.sub(rb"\1[\2]", src)
        alt = parser.parse(shimmed)
        if _error_count(alt.root_node) < _error_count(tree.root_node):
            tree, src = alt, shimmed
            legacy.append("curly_brace_string_offset")
    fp = _FileParser(repo, path, src, content_hash, commit_sha, db, is_third_party, is_generated,
                     table_helpers)  # fmt: skip
    main_scope = _Scope(func_uid=fp.result.main_uid, cls=None, is_main=True)
    fp.walk(tree.root_node, main_scope)
    fp.finish_scope(main_scope)
    res = fp.finish(tree.root_node)
    if legacy:
        res.graph.nodes[res.file_uid].props["removed_syntax"] = legacy
    return res


_CURLY_OFFSET = re.compile(rb"(\$[A-Za-z_]\w*)\{(\$?\w+)\}")


def _error_count(n: Node) -> int:
    if n.type == "ERROR" or n.is_missing:
        return 1
    return sum(_error_count(c) for c in n.children) if n.has_error else 0
