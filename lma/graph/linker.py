"""Cross-repo linking: outbound HTTP calls -> Endpoint nodes (CALLS_HTTP).

Shared DB tables need no linking step: DbTable nodes are project-level, so every
repo's READS/WRITES already meet on the same node.
Unmatched calls are kept as UNRESOLVED edges to placeholder endpoints, never dropped.
A literal URL on a public host (e.g. http://www.oscommerce.com/...) is an external service,
not one of the project's repos: it is surfaced as UNRESOLVED "external host", never linked.
Repos can declare the hosts they are served on (manifest `hosts:`) to make this exact.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

from lma.adapters.common import endpoint_key
from lma.adapters.php.adapter import Const, Env, Lit, Part, RawHttp
from lma.ir import Confidence, Edge, EdgeKind, IRGraph, Node, NodeKind


@dataclass
class LinkStats:
    http_linked: int = 0
    http_unresolved: int = 0
    http_not_http: int = 0
    http_external: int = 0


@dataclass(frozen=True)
class _Ep:
    uid: str
    repo: str
    path: str
    param: str | None
    value: str | None


def _endpoint_index(g: IRGraph) -> list[_Ep]:
    out: list[_Ep] = []
    for n in g.by_kind(NodeKind.ENDPOINT):
        if n.props.get("endpoint_kind") != "http" or n.props.get("resolved") is False:
            continue
        route = n.name.split(" ", 1)[1] if " " in n.name else n.name
        path, _, query = route.partition("?")
        param, _, value = query.partition("=")
        out.append(_Ep(n.uid, n.repo or "", path, param or None, value or None))
    return out


INTERNAL_SUFFIXES = (".local", ".internal", ".lan", ".localhost", ".test", ".example", ".intranet")


def is_internal_host(host: str) -> bool:
    """No dot, localhost, a private IP or an internal-only suffix -> one of ours."""
    host = host.lower().rstrip(".")
    if "." not in host or host == "localhost" or host.endswith(INTERNAL_SUFFIXES):
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


def evaluate_url(parts: list[Part], constants: dict[str, str | None]) -> tuple[str | None, str]:
    """Return (url_or_None, best_known_tail).

    url is None when part of the scheme/host/path is only known at runtime; the literal
    tail after the last unknown piece is then returned for best-effort matching.
    """
    pieces: list[str | None] = []
    for p in parts:
        if isinstance(p, Lit):
            pieces.append(p.text)
        elif isinstance(p, Const):
            pieces.append(constants.get(p.name))
        else:
            pieces.append(None)
    if all(x is not None for x in pieces):
        return "".join(x for x in pieces if x is not None), ""
    first_unknown = next(i for i, x in enumerate(pieces) if x is None)
    prefix = "".join(x for x in pieces[:first_unknown] if x is not None)
    if "?" in prefix:
        # Only query-string values are runtime (e.g. '...?id=' . $row['id']): the route is known.
        return prefix, ""
    # keep the literal tail after the last unknown piece (e.g. getenv('X') . '/log')
    last_unknown = max(i for i, x in enumerate(pieces) if x is None)
    tail = "".join(x for x in pieces[last_unknown + 1 :] if x is not None)
    return None, tail


def _url_path_query(url: str) -> tuple[str, dict[str, str]]:
    parts = urlsplit(url)
    path = parts.path if parts.scheme else url.split("?", 1)[0]
    query = dict(parse_qsl(parts.query if parts.scheme else url.partition("?")[2]))
    return path or "/", query


def _tail_match(path: str, template: str) -> int:
    """Literal segments matched when `path` ends with `template` (0 = no match).

    Case-insensitive (ASP.NET routes are); a `{id}` template segment matches any segment.
    Matching from the end lets a deploy prefix (/billing/api/invoice) still match.
    """
    want = [s for s in template.lower().split("/") if s]
    have = [s for s in path.lower().split("/") if s]
    if not want or len(want) > len(have):
        return 0
    score = 0
    for w, h in zip(reversed(want), reversed(have), strict=False):
        if w.startswith("{") and w.endswith("}"):
            continue
        if w != h:
            return 0
        score += 1
    return score if score else 0


def _match(path: str, query: dict[str, str], eps: list[_Ep]) -> list[_Ep]:
    scored = [(e, _tail_match(path, e.path)) for e in eps]
    scored = [(e, sc) for e, sc in scored if sc]
    if not scored:
        return []
    # most literal segments wins; then the longer template (more specific)
    best = max((sc, len(e.path)) for e, sc in scored)
    cands = [e for e, sc in scored if (sc, len(e.path)) == best]
    dispatch = [e for e in cands if e.param and query.get(e.param) == e.value]
    if dispatch:
        return dispatch
    return [e for e in cands if e.param is None]


def link_http(
    calls: list[tuple[str, RawHttp]],
    constants_by_repo: dict[str, dict[str, str | None]],
    g: IRGraph,
    repo_hosts: dict[str, list[str]] | None = None,
) -> LinkStats:
    stats = LinkStats()
    eps = _endpoint_index(g)
    served_by: dict[str, set[str]] = {}
    for r, hosts in (repo_hosts or {}).items():
        for h in hosts:
            served_by.setdefault(h.lower(), set()).add(r)
    for repo, call in calls:
        url, tail = evaluate_url(call.parts, constants_by_repo.get(repo, {}))
        if url is not None and not url.lower().startswith(("http://", "https://", "/")):
            stats.http_not_http += 1  # e.g. constant resolved to a local file path
            continue
        dynamic_base = url is None
        target_text = url if url is not None else tail
        host = (urlsplit(url).hostname or "") if url else ""
        external = bool(host) and host.lower() not in served_by and not is_internal_host(host)
        matches: list[_Ep] = []
        if target_text.startswith(("/", "http")) and not external:
            path, query = _url_path_query(target_text)
            cands = eps
            if host.lower() in served_by:
                cands = [e for e in eps if e.repo in served_by[host.lower()]]
            matches = _match(path, query, cands) if path != "/" else []
        if matches:
            conf = Confidence.DYNAMIC if dynamic_base or len(matches) > 1 else Confidence.STATIC
            for ep in matches:
                g.add_edge(
                    Edge(
                        kind=EdgeKind.CALLS_HTTP,
                        src=call.caller,
                        dst=ep.uid,
                        confidence=conf,
                        evidence=call.evidence,
                        props={
                            "method": call.method,
                            "url": url or f"{{?}}{tail}",
                            "cross_repo": ep.repo != repo,
                        },
                    )
                )
            stats.http_linked += 1
            continue
        placeholder = Node(
            kind=NodeKind.ENDPOINT,
            key=endpoint_key("?", call.raw),
            name=call.raw,
            confidence=Confidence.DYNAMIC,
            props={"resolved": False, "endpoint_kind": "http"},
        )
        g.add_node(placeholder)
        unknown = [p.name for p in call.parts if isinstance(p, Env | Const)]
        g.add_edge(
            Edge(
                kind=EdgeKind.UNRESOLVED,
                src=call.caller,
                dst=placeholder.uid,
                confidence=Confidence.DYNAMIC,
                evidence=call.evidence,
                props={
                    "reason": f"external host {host}"
                    if external
                    else ("url built at runtime" if dynamic_base else "no matching endpoint"),
                    "target_kind": "Endpoint",
                    "raw": call.raw,
                    "unknown_inputs": unknown,
                    "method": call.method,
                },
            )
        )
        if external:
            stats.http_external += 1
        else:
            stats.http_unresolved += 1
    return stats
