"""Second build of the graph: is it deterministic, and does Neo4j hold what was built?

1. Build the IR twice, in two fresh processes with different PYTHONHASHSEED values (catches
   set / dict ordering leaking into the graph), and diff the canonical forms.
2. Diff the IR against a read-back of the project from Neo4j (catches loader losses, e.g.
   edges whose end node does not exist are silently not created).

Run as a module to dump one build:  python -m lma.graph.verify.rebuild <target> <out.json>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.ir import IRGraph

MAX_LISTED = 50
# compared for nodes / edges read back from Neo4j (later steps add properties of their own)
STORE_NODE_FIELDS = ("kind", "name", "repo", "path", "line_start", "line_end")


def canonical(g: IRGraph) -> dict[str, Any]:
    nodes = {}
    for nid in sorted(g.nodes):
        n = g.nodes[nid]
        nodes[nid] = {
            "kind": n.kind.value,
            "name": n.name,
            "repo": n.repo,
            "path": n.path,
            "line_start": n.line_start,
            "line_end": n.line_end,
            "content_hash": n.content_hash,
            "commit_sha": n.commit_sha,
            "confidence": n.confidence.value,
            "props": json.loads(json.dumps(n.props, sort_keys=True, default=str)),
        }
    edges = {}
    for key in sorted(g.edges):
        e = g.edges[key]
        ev = e.evidence
        edges[key] = {
            "kind": e.kind.value,
            "src": e.src,
            "dst": e.dst,
            "confidence": e.confidence.value,
            "evidence": [ev.repo, ev.path, ev.line_start, ev.line_end] if ev else None,
            "props": json.loads(json.dumps(e.props, sort_keys=True, default=str)),
        }
    return {"nodes": nodes, "edges": edges}


@dataclass
class GraphDiff:
    label: str
    nodes: tuple[int, int] = (0, 0)  # (a, b) counts
    edges: tuple[int, int] = (0, 0)
    counts: dict[str, int] = field(default_factory=dict)
    examples: dict[str, list[str]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def differences(self) -> int:
        return sum(self.counts.values())

    def add(self, kind: str, items: list[str]) -> None:
        self.counts[kind] = len(items)
        if items:
            self.examples[kind] = sorted(items)[:MAX_LISTED]

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["differences"] = self.differences
        return d


def diff_canonical(a: dict[str, Any], b: dict[str, Any], label: str) -> GraphDiff:
    d = GraphDiff(label, (len(a["nodes"]), len(b["nodes"])), (len(a["edges"]), len(b["edges"])))
    for part in ("nodes", "edges"):
        ka, kb = set(a[part]), set(b[part])
        d.add(f"{part}_only_in_first", list(ka - kb))
        d.add(f"{part}_only_in_second", list(kb - ka))
        d.add(f"{part}_changed", [k for k in ka & kb if a[part][k] != b[part][k]])
    return d


def dump_build(target: Path, out: Path, workspace_root: Path | None = None) -> None:
    from lma.graph.build import build_project
    from lma.ingest.manifest import discover_manifest, load_manifest

    m = (
        load_manifest(target, workspace_root)
        if target.is_file()
        else discover_manifest(target, workspace_root)
    )
    g, _ = build_project(m)
    out.write_text(json.dumps(canonical(g), sort_keys=True))


def build_twice(
    target: Path, workspace_root: Path | None = None, seeds: tuple[str, str] = ("11", "29")
) -> GraphDiff:
    """Two builds in fresh processes with different hash seeds, diffed."""
    with tempfile.TemporaryDirectory(prefix="lma-rebuild-") as tmp:
        outs = []
        for seed in seeds:
            out = Path(tmp) / f"build-{seed}.json"
            argv = [sys.executable, "-m", "lma.graph.verify.rebuild", str(target), str(out)]
            if workspace_root is not None:
                argv += ["--workspace-root", str(workspace_root)]
            env = {**os.environ, "PYTHONHASHSEED": seed}
            run = subprocess.run(  # noqa: S603 - this interpreter, our own module
                argv,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=3600,
            )
            if run.returncode != 0:
                raise RuntimeError(
                    f"rebuild with PYTHONHASHSEED={seed} failed: {run.stderr.strip()[-400:]}"
                )
            outs.append(json.loads(out.read_text()))
    d = diff_canonical(outs[0], outs[1], f"build A (seed {seeds[0]}) vs build B (seed {seeds[1]})")
    return d


def diff_store(
    ir: dict[str, Any], store_nodes: list[dict[str, Any]], store_edges: list[dict[str, Any]]
) -> GraphDiff:
    """IR (canonical) vs the Neo4j read-back. Edges whose end is not an IR node cannot be
    stored; they are counted on their own, not as loader losses."""
    sn = {r["id"]: r for r in store_nodes}
    se = {f"{r['type']}|{r['src']}|{r['dst']}": r for r in store_edges}
    ir_nodes = ir["nodes"]
    storable = {
        k: e for k, e in ir["edges"].items() if e["src"] in ir_nodes and e["dst"] in ir_nodes
    }
    d = GraphDiff("IR vs Neo4j", (len(ir_nodes), len(sn)), (len(storable), len(se)))
    d.add("nodes_missing_in_store", [k for k in ir_nodes if k not in sn])
    d.add("nodes_extra_in_store", [k for k in sn if k not in ir_nodes])
    d.add(
        "nodes_changed",
        [
            k
            for k in ir_nodes
            if k in sn and any(ir_nodes[k][f] != sn[k].get(f) for f in STORE_NODE_FIELDS)
        ],
    )
    d.add("edges_missing_in_store", [k for k in storable if k not in se])
    d.add("edges_extra_in_store", [k for k in se if k not in storable])
    changed = []
    for k, e in storable.items():
        if k in se and e["evidence"] is not None:
            r = se[k]
            if [r.get("ev_path"), r.get("ev_line_start")] != [e["evidence"][1], e["evidence"][2]]:
                changed.append(k)
    d.add("edges_evidence_changed", changed)
    dangling = len(ir["edges"]) - len(storable)
    if dangling:
        d.notes.append(
            f"{dangling} IR edge(s) point at a node that does not exist; the loader "
            "cannot store them (not counted as differences)"
        )
    return d


def _main(argv: list[str]) -> int:
    if len(argv) not in (2, 4):
        print(
            "usage: python -m lma.graph.verify.rebuild <target> <out.json> "
            "[--workspace-root <dir>]",
            file=sys.stderr,
        )
        return 2
    ws = Path(argv[3]) if len(argv) == 4 else None
    dump_build(Path(argv[0]), Path(argv[1]), ws)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
