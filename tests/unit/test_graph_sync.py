"""Incremental graph update: the plan writes only what changed (no database)."""

from __future__ import annotations

from typing import Any

from lma.graph.sync import HASH, plan_sync, row_hash, stamped


def node(uid: str, kind: str = "Function", **props: Any) -> dict[str, Any]:
    return {"uid": f"p|{uid}", "id": uid, "kind": kind, "project_id": "p", **props}


def edge(src: str, dst: str, rel: str = "CALLS", **props: Any) -> tuple[str, dict[str, Any]]:
    return rel, {"src": f"p|{src}", "dst": f"p|{dst}", "props": {"project_id": "p", **props}}


def stored(nodes: list[dict[str, Any]], edges: list[tuple[str, dict[str, Any]]]) -> tuple[
    dict[str, dict[str, Any]], dict[tuple[str, str, str], str | None]
]:  # fmt: skip
    """What Neo4j holds after a load of these rows."""
    sn = {n["uid"]: {"hash": row_hash(n), "kind": n["kind"], "repo": n.get("repo"),
                     "path": n.get("path")} for n in nodes}  # fmt: skip
    se = {(r["src"], rel, r["dst"]): row_hash(r["props"]) for rel, r in edges}
    return sn, se  # type: ignore[return-value]


NODES = [
    node("File:web:a.php", "File", repo="web", path="a.php", content_hash="h1"),
    node("Function:web:f", repo="web", path="b.php", line_start=1),
    node("Function:web:g", repo="web", path="b.php", line_start=9),
    node("DbTable:default:orders", "DbTable"),
    node("File:web:b.php", "File", repo="web", path="b.php", content_hash="b1"),
    node("Function:web:k", repo="web", path="a.php", line_start=3),
]
EDGES = [
    edge("Function:web:f", "Function:web:g", ev_repo="web", ev_path="b.php"),
    edge("Function:web:g", "DbTable:default:orders", "WRITES", ev_repo="web", ev_path="b.php",
         ev_line_start=12),
    edge("Function:web:k", "Function:web:f", ev_repo="web", ev_path="a.php"),
]  # fmt: skip


def test_nothing_changed_means_nothing_is_written() -> None:
    plan = plan_sync(NODES, EDGES, *stored(NODES, EDGES))
    assert plan.writes == 0 and plan.nodes_unchanged == 6 and plan.edges_unchanged == 3
    assert plan.stats["files_changed"] == []


def test_one_edited_file_touches_only_what_is_in_that_file() -> None:
    new_nodes = [
        NODES[0],
        NODES[1],  # f: its own row is identical, but its file changed -> rewritten
        node("Function:web:g", repo="web", path="b.php", line_start=11),  # moved down
        NODES[3],
        node("File:web:b.php", "File", repo="web", path="b.php", content_hash="b2"),  # edited
        NODES[5],
        node("Function:web:h", repo="web", path="b.php", line_start=20),  # new function
    ]
    new_edges = [
        EDGES[0],  # identical row, evidence in the edited file -> rewritten
        edge("Function:web:g", "DbTable:default:orders", "WRITES", ev_repo="web",
             ev_path="b.php", ev_line_start=14),
        EDGES[2],  # evidence in a.php: untouched
        edge("Function:web:h", "Function:web:f", ev_repo="web", ev_path="b.php"),
    ]  # fmt: skip
    plan = plan_sync(new_nodes, new_edges, *stored(NODES, EDGES))
    s = plan.stats
    assert (s["nodes_added"], s["nodes_changed"], s["nodes_removed"], s["nodes_unchanged"]) == (
        1, 3, 0, 3,
    )  # fmt: skip
    assert (s["edges_added"], s["edges_changed"], s["edges_removed"], s["edges_unchanged"]) == (
        1, 2, 0, 1,
    )  # fmt: skip
    assert s["files_changed"] == ["web/b.php"]
    assert sorted(r["id"] for r in plan.update_nodes) == [
        "File:web:b.php", "Function:web:f", "Function:web:g",
    ]  # fmt: skip
    assert [r["id"] for r in plan.create_nodes["Function"]] == ["Function:web:h"]
    assert all(HASH in r for r in plan.update_nodes) and all(
        HASH in r["props"] for rows in plan.write_edges.values() for r in rows
    )


def test_removed_code_is_deleted_but_other_commands_nodes_and_edges_are_kept() -> None:
    sn, se = stored(NODES, EDGES)
    sn["p|Feature:web:checkout"] = {"hash": None, "kind": "Feature", "repo": "web", "path": None}
    se[("p|Function:web:f", "BELONGS_TO", "p|Feature:web:checkout")] = None  # from `lma features`
    se[("p|Function:web:f", "CALLS", "p|Function:web:x")] = None  # a runtime-trace edge
    kept = [n for n in NODES if n["id"] != "Function:web:g"]
    plan = plan_sync(kept, [EDGES[2]], sn, se)  # g and its two ingest edges are gone
    assert plan.delete_nodes == ["p|Function:web:g"]
    assert plan.delete_edges == {
        "CALLS": [{"src": "p|Function:web:f", "dst": "p|Function:web:g"}],
        "WRITES": [{"src": "p|Function:web:g", "dst": "p|DbTable:default:orders"}],
    }
    assert plan.stats["nodes_removed"] == 1 and plan.stats["edges_removed"] == 2


def test_hash_ignores_itself_and_sees_every_property() -> None:
    a = node("Function:web:f", line_start=1)
    assert row_hash(stamped(a)) == row_hash(a) and stamped(a)[HASH] == row_hash(a)
    assert row_hash({**a, "line_start": 2}) != row_hash(a)
    assert row_hash({**a, "verdict": "confirmed"}) != row_hash(a)  # a new ingest fact counts
