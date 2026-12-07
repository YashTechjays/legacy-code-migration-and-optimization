"""Write Feature nodes and BELONGS_TO edges onto a project's graph.

Idempotent: the project's Feature nodes (and their edges) are replaced on every run. Feature
ids come from the primary entry point, not from the model's name, so they are stable across
runs. A re-ingest of the project (`replace_project`) removes them; run `lma features` again.

Feature properties: name, description, feature_kind (feature | shared | plugin), entries, tables
(own reads / writes), calls_features / called_by_features, shares_tables_with, rules
(text + citation, cited rules only), unknowns, unresolved, named_by, cluster_rule, and for
plug-in families plugin_dir, loaders (the unresolved includes) and loaded_by_features
(candidates); features list loads_plugins.
Location = the primary entry point. BELONGS_TO carries role (entry | handler | member |
plugin) and the member's own location as evidence.
"""

from __future__ import annotations

import json
from typing import Any

from lma.graph.store import GraphStore
from lma.summarise.citations import CITE
from lma.summarise.features import own_tables
from lma.summarise.graphview import ProjectGraph
from lma.summarise.naming import Named
from lma.summarise.prompts import FEATURE_PROMPT_VERSION


def _loc(token: str | None) -> dict[str, Any]:
    m = CITE.fullmatch(token or "")
    if not m:
        return {}
    return {
        "repo": m.group(1),
        "path": m.group(2),
        "line_start": int(m.group(3)),
        "line_end": int(m.group(4) or m.group(3)),
    }


def feature_rows(
    g: ProjectGraph, named: list[Named]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    p = g.project
    for n in named:
        c = n.cluster
        reads, writes = own_tables(g, c.members)
        key = c.id.removeprefix("Feature:")
        primary = c.primary
        loc = _loc(primary.cite if primary else (c.loaders[0][1] if c.loaders else None))
        props: dict[str, Any] = {
            "uid": f"{p}|{c.id}",
            "id": c.id,
            "project_id": p,
            "kind": "Feature",
            "key": key,
            "name": n.name,
            "description": n.description,
            "confidence": "static",
            "feature_kind": c.kind,
            "repo": c.repo,
            "entries": [e.id for e in c.entries],
            "tables_read": sorted(reads),
            "tables_written": sorted(writes),
            "tables_via_shared_code": sorted(
                (set(c.reads) | set(c.writes)) - set(reads) - set(writes)
            ),
            "calls_features": c.calls_features,
            "called_by_features": c.called_by_features,
            "shares_tables_with": [
                f"{o}: {', '.join(t)}" for o, t in sorted(c.shares_tables_with.items())
            ],
            "rules": [f"{r['text']} {r['cite']}" for r in n.rules],
            "rules_json": json.dumps(n.rules),
            "unknowns": n.unknowns,
            "unresolved": [f"`{raw}` in {src} {ct or ''}".strip() for src, raw, ct in c.unresolved],
            "members": len(c.members),
            "named_by": n.named_by,
            "name_status": n.status,
            "prompt_version": FEATURE_PROMPT_VERSION if n.named_by != "deterministic" else "",
            "cluster_rule": "; ".join(c.rule),
            "truncated": c.truncated,
            "loads_plugins": c.loads_plugins,
            "loaded_by_features": c.loaded_by_features,
            "plugin_dir": c.plugin_dir,
            "loaders": [f"{raw} {ct}".strip() for raw, ct in c.loaders],
        }
        props.update(loc)
        nodes.append({k: v for k, v in props.items() if v is not None})
        roles: dict[str, str] = {e.id: "entry" for e in c.entries}
        for h in c.handlers:
            roles.setdefault(h, "plugin" if c.kind == "plugin" else "handler")
        for f in c.members:
            roles.setdefault(f, "member")
        for src, role in sorted(roles.items()):
            ev = _loc(g.node_cite(src))
            edge = {"role": role, "project_id": p, "confidence": "static"}
            if ev:
                edge.update(
                    {
                        "ev_repo": ev["repo"],
                        "ev_path": ev["path"],
                        "ev_line_start": ev["line_start"],
                        "ev_line_end": ev["line_end"],
                    }
                )
            edges.append({"src": f"{p}|{src}", "dst": f"{p}|{c.id}", "props": edge})
    return nodes, edges


async def write_features(store: GraphStore, g: ProjectGraph, named: list[Named]) -> dict[str, int]:
    nodes, edges = feature_rows(g, named)
    drv = store.driver
    await drv.execute_query("MATCH (f:Feature {project_id: $p}) DETACH DELETE f", {"p": g.project})
    if nodes:
        await drv.execute_query(
            "UNWIND $rows AS r CREATE (n:Node:Feature) SET n = r", {"rows": nodes}
        )
    created = 0
    for i in range(0, len(edges), 2000):
        res = await drv.execute_query(
            "UNWIND $rows AS r MATCH (a:Node {uid: r.src}) MATCH (b:Feature {uid: r.dst}) "
            "CREATE (a)-[e:BELONGS_TO]->(b) SET e = r.props RETURN count(e) AS c",
            {"rows": edges[i : i + 2000]},
        )
        created += int(res.records[0]["c"]) if res.records else 0
    return {"features": len(nodes), "belongs_to": created}
