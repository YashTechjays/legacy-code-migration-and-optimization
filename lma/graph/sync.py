"""Incremental graph update: write only what changed since the last ingest.

Parsing still builds the whole IR graph (cross-file and cross-repo links need all of it).
This module compares that graph with what Neo4j holds and plans the smallest write:

- every node and edge written by an ingest carries `ingest_hash`, a hash of its properties;
- a node / edge whose hash is unchanged is not touched, so what other commands put on it
  (triage buckets, graph-verification verdicts, query stats) survives a re-ingest;
- a changed one is rewritten from scratch (its old annotations described other code);
- one that is gone is deleted; nodes and edges that no ingest wrote (Feature nodes,
  runtime-trace edges: no `ingest_hash`) are never deleted here.

Pure functions; the Cypher is in GraphStore.sync_project. Framework-free.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

HASH = "ingest_hash"
EdgeKey = tuple[str, str, str]  # (src uid, relationship type, dst uid)


def row_hash(props: dict[str, Any]) -> str:
    body = {k: v for k, v in props.items() if k != HASH}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:20]


def stamped(props: dict[str, Any]) -> dict[str, Any]:
    return {**props, HASH: row_hash(props)}


@dataclass
class SyncPlan:
    create_nodes: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # kind -> rows
    update_nodes: list[dict[str, Any]] = field(default_factory=list)
    delete_nodes: list[str] = field(default_factory=list)  # uids
    write_edges: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # type -> rows
    delete_edges: dict[str, list[dict[str, str]]] = field(default_factory=dict)  # type -> rows
    nodes_unchanged: int = 0
    edges_unchanged: int = 0
    edges_added: int = 0
    edges_changed: int = 0
    files_changed: list[str] = field(default_factory=list)  # repo/path of File nodes touched

    @property
    def stats(self) -> dict[str, Any]:
        return {
            "nodes_added": sum(len(v) for v in self.create_nodes.values()),
            "nodes_changed": len(self.update_nodes),
            "nodes_removed": len(self.delete_nodes),
            "nodes_unchanged": self.nodes_unchanged,
            "edges_added": self.edges_added,
            "edges_changed": self.edges_changed,
            "edges_removed": sum(len(v) for v in self.delete_edges.values()),
            "edges_unchanged": self.edges_unchanged,
            "files_changed": sorted(self.files_changed),
        }

    @property
    def writes(self) -> int:
        s = self.stats
        counted = [k for k in s if k.startswith(("nodes_", "edges_")) and "unchanged" not in k]
        return sum(int(s[k]) for k in counted)


def _file_label(row: dict[str, Any]) -> str | None:
    if row.get("kind") == "File" and row.get("repo") and row.get("path"):
        return f"{row['repo']}/{row['path']}"
    return None


def plan_sync(
    node_rows: list[dict[str, Any]],
    edge_rows: list[tuple[str, dict[str, Any]]],
    stored_nodes: dict[str, dict[str, Any]],
    stored_edges: dict[EdgeKey, str | None],
) -> SyncPlan:
    """node_rows: GraphStore.node_row output. edge_rows: (type, GraphStore.edge_row output).
    stored_nodes: uid -> {hash, kind, repo, path}. stored_edges: key -> ingest hash (None
    for an edge no ingest wrote)."""
    plan = SyncPlan()
    # Files whose content changed: every node in such a file and every edge whose evidence
    # is in it is rewritten, even when its own row is identical (a function edited in place
    # keeps its lines, but what other commands said about it no longer holds).
    stamped_nodes = [stamped(row) for row in node_rows]
    dirty: set[str] = set()
    for new in stamped_nodes:
        label = _file_label(new)
        old = stored_nodes.get(new["uid"])
        if label and (old is None or old.get("hash") != new[HASH]):
            dirty.add(label)
    seen: set[str] = set()
    for new in stamped_nodes:
        seen.add(new["uid"])
        old = stored_nodes.get(new["uid"])
        in_dirty_file = f"{new.get('repo')}/{new.get('path')}" in dirty
        if old is None:
            plan.create_nodes.setdefault(str(new["kind"]), []).append(new)
        elif old.get("hash") == new[HASH] and not in_dirty_file:
            plan.nodes_unchanged += 1
        else:
            plan.update_nodes.append(new)
    for uid, old in stored_nodes.items():
        if uid not in seen and old.get("hash") is not None:  # ours, and gone from the code
            plan.delete_nodes.append(uid)
            label = _file_label(old)
            if label:
                dirty.add(label)
    plan.files_changed = sorted(dirty)
    keys: set[EdgeKey] = set()
    for rel, row in edge_rows:
        props = stamped(row["props"])
        key = (str(row["src"]), rel, str(row["dst"]))
        keys.add(key)
        in_dirty_file = f"{props.get('ev_repo')}/{props.get('ev_path')}" in dirty
        if key in stored_edges and stored_edges[key] == props[HASH] and not in_dirty_file:
            plan.edges_unchanged += 1
            continue
        if key in stored_edges:
            plan.edges_changed += 1
        else:
            plan.edges_added += 1
        plan.write_edges.setdefault(rel, []).append({**row, "props": props})
    for (src, rel, dst), old_hash in stored_edges.items():
        if (src, rel, dst) not in keys and old_hash is not None:
            plan.delete_edges.setdefault(rel, []).append({"src": src, "dst": dst})
    return plan
