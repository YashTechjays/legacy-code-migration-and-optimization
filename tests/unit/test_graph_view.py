"""Graph view for the demo page (lma/api/graph_view.py): which nodes and edges an answer cited."""

from __future__ import annotations

from typing import Any

from lma.api.graph_view import mark_hits, parse_cites


def _graph() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    nodes = [
        {
            "id": "F:main",
            "kind": "Function",
            "repo": "shop",
            "path": "checkout.php",
            "a": 1,
            "b": 29,
        },
        {
            "id": "F:place",
            "kind": "Function",
            "repo": "shop",
            "path": "checkout.php",
            "a": 10,
            "b": 17,
        },
        {
            "id": "F:notify",
            "kind": "Function",
            "repo": "shop",
            "path": "notify.php",
            "a": 2,
            "b": 6,
        },
        {
            "id": "T:orders",
            "kind": "DbTable",
            "repo": None,
            "path": "db/schema.sql",
            "a": 3,
            "b": 3,
        },
    ]
    edges = [
        {"src": "F:main", "type": "CALLS", "dst": "F:place", "ev_repo": "shop",
         "ev_path": "checkout.php", "ev_a": 20, "ev_b": 20},
        {"src": "F:place", "type": "WRITES", "dst": "T:orders", "ev_repo": "shop",
         "ev_path": "checkout.php", "ev_a": 12, "ev_b": 12},
        {"src": "F:place", "type": "CALLS", "dst": "F:notify", "ev_repo": "shop",
         "ev_path": "checkout.php", "ev_a": 15, "ev_b": 15},
    ]  # fmt: skip
    return nodes, edges


def _hits(text: str) -> tuple[set[str], set[tuple[str, str]]]:
    nodes, edges = _graph()
    mark_hits(nodes, edges, parse_cites(text))
    return ({n["id"] for n in nodes if n["hit"]},
            {(e["src"], e["dst"]) for e in edges if e["hit"]})  # fmt: skip


def test_a_line_citation_marks_its_edge_and_both_ends() -> None:
    nodes, edges = _hits("place_order writes orders [shop/checkout.php:L12-L12].")
    assert edges == {("F:place", "T:orders")}
    assert nodes == {"F:place", "T:orders"}  # not the whole checkout.php#main


def test_a_whole_function_citation_marks_the_function_not_every_edge() -> None:
    nodes, edges = _hits("The entry point [shop/checkout.php:L1-L29].")
    assert edges == set() and nodes == {"F:main"}


def test_citations_elsewhere_mark_nothing() -> None:
    assert _hits("[other/checkout.php:L12]") == (set(), set())
    assert _hits("no citations at all") == (set(), set())
