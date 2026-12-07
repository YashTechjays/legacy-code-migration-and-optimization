"""Node / edge counts of one build (no Neo4j). usage: counts.py <manifest.yaml> <out.json>"""

import json
import sys
from collections import Counter
from pathlib import Path

from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest

m = load_manifest(Path(sys.argv[1]))
g, rep = build_project(m)
nodes = Counter(n.kind.value for n in g.nodes.values())
edges = Counter(e.kind.value for e in g.edges.values())
fn_calls = [
    e
    for e in g.edges.values()
    if e.kind.value == "CALLS" and e.src.startswith("Function:") and e.dst.startswith("Function:")
]
funcs = [n for n in g.nodes.values() if n.kind.value == "Function"]
names = Counter((n.repo, n.name) for n in funcs)
out = {
    "project": m.project,
    "nodes": dict(sorted(nodes.items())),
    "edges": dict(sorted(edges.items())),
    "nodes_total": len(g.nodes),
    "edges_total": len(g.edges),
    "function_to_function_calls": len(fn_calls),
    "functions": len(funcs),
    "distinct_function_names": len(names),
    "names_with_several_nodes": sum(1 for c in names.values() if c > 1),
    "nodes_sharing_a_name": sum(c for c in names.values() if c > 1),
    "with_signature": sum(1 for n in funcs if n.props.get("signature")),
    "repos": rep.repos,
}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k != "repos"}, indent=1))
