"""Embeddings: documents built from summaries / feature nodes / graph facts, the incremental
embed run, the semantic_search tool (validation, evidence, project + model isolation) and
its registration (all tools, never the demo slice). Uses HashEmbedder: no model here."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.graph.build import build_project
from lma.graph.store import edge_row, node_row
from lma.ingest.manifest import load_manifest
from lma.mcp_server.semantic_tools import SemanticTools, check_inputs
from lma.summarise.cache import Entry
from lma.summarise.embed import HashEmbedder, ModelInfo
from lma.summarise.embed_docs import Doc, build_docs, embed_project, words
from lma.summarise.graphview import ProjectGraph
from lma.summarise.vectors import MemoryVectorStore, VectorRow

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "features" / "plugshop"


@pytest.fixture(scope="module")
def graph() -> ProjectGraph:
    ir, _ = build_project(load_manifest(ROOT / "manifest.yaml"))
    nodes = [node_row("plugshop", n) for n in ir.nodes.values()]
    edges = []
    for e in ir.edges.values():
        r = edge_row("plugshop", e)
        edges.append({**r["props"], "type": e.kind.value, "src": e.src, "dst": e.dst})
    return ProjectGraph.from_export("plugshop", nodes, edges)


def _summary(node: str, level: str, text: str, cite: str | None = None) -> Entry:
    return Entry(
        f"k-{node}", "plugshop", node, level, "m", "v", None,
        {"name": node, "summary": text, "cite": cite,
         "claims": [{"text": "claim one", "cite": "[shop/orders.php:L2-L3]"}]},
    )  # fmt: skip


class CountingEmbedder(HashEmbedder):
    def __init__(self) -> None:
        super().__init__()
        self.embedded: list[str] = []

    def passages(self, texts: list[str]) -> list[list[float]]:
        self.embedded += texts
        return super().passages(texts)


def test_words_split_identifiers() -> None:
    assert words("tep_validate_password") == "tep validate password"
    assert words("getUserById") == "get user by id"
    assert words("includes/classes/cc_validation.php") == "includes classes cc validation php"


def test_docs_from_facts_summaries_and_features(graph: ProjectGraph) -> None:
    sums = [
        _summary("Function:shop:payment::selection", "function", "lists the payment options"),
        _summary("Dir:shop:includes", "module", "shared code"),  # no own span
    ]
    feats = [{"id": "Feature:shop:checkout", "name": "Checkout", "description": "pay",
              "entries": ["ANY /checkout_shipping.php"], "tables_written": ["orders"],
              "rules_json": '[{"rule": "orders start pending"}]', "repo": "shop",
              "path": "checkout_shipping.php", "line_start": 1, "line_end": 9}]  # fmt: skip
    docs, _ = build_docs(graph, sums, feats)
    by = {d.node_id: d for d in docs}
    sel = by["Function:shop:payment::selection"]
    assert sel.source == "summary" and "lists the payment options" in sel.text
    assert "function payment::selection" in sel.text  # the facts card is appended
    assert by["Dir:shop:includes"].path == "orders.php"  # first cited claim
    feat = by["Feature:shop:checkout"]
    assert feat.source == "feature" and "orders start pending" in feat.text
    assert "writes tables: orders" in feat.text
    card = by["Function:shop:cod::selection"]
    assert card.source == "facts" and card.path == "includes/modules/payment/cod.php"
    assert card.line_start is not None
    assert not any(d.node_id.endswith("#main") for d in docs)  # file mains: in the file card
    file_card = by["File:shop:contact_us.php"]
    assert file_card.level == "file" and "entry points: ANY /contact_us.php" in file_card.text
    assert all(d.repo and d.path for d in docs)  # every document has evidence


def test_secrets_are_redacted_before_embedding(graph: ProjectGraph) -> None:
    secret = "password = 'Xk9#mQ2$vL7pW4zR'"  # noqa: S105 - test data
    docs, redactions = build_docs(graph, [_summary("Repo:shop", "repo", f"uses {secret}")])
    text = next(d.text for d in docs if d.node_id == "Repo:shop")
    assert "Xk9#mQ2$vL7pW4zR" not in text and redactions >= 1


async def test_embed_is_incremental(graph: ProjectGraph) -> None:
    store, emb = MemoryVectorStore(), CountingEmbedder()
    docs, _ = build_docs(graph, [])
    first = await embed_project("plugshop", docs, store, emb)
    assert first.embedded == len(docs) == first.documents and first.unchanged == 0
    again = await embed_project("plugshop", docs, store, emb)
    assert (again.embedded, again.unchanged, again.deleted) == (0, len(docs), 0)
    d0 = docs[0]
    edited = Doc(d0.node_id, d0.level, d0.source, d0.text + " more", d0.repo, d0.path,
                 d0.line_start, d0.line_end)  # fmt: skip
    changed = [edited, *docs[1:]]
    emb.embedded.clear()
    third = await embed_project("plugshop", changed[:-1], store, emb)
    assert (third.embedded, third.deleted) == (1, 1) and emb.embedded == [changed[0].text]
    # another model never reuses these rows
    other = CountingEmbedder()
    other.info = ModelInfo("other", "x", "x", "x", "1" * 64, other.info.dim)
    assert (await embed_project("plugshop", docs, store, other)).embedded == len(docs)


def _row(project: str, node: str, text: str, model: str, emb: HashEmbedder) -> VectorRow:
    return VectorRow(project, node, model, "function", "facts", "h", "r", "a.php", 3, 9, text,
                     emb.passages([text])[0])  # fmt: skip


async def test_semantic_search_evidence_and_isolation() -> None:
    emb = HashEmbedder()
    store = MemoryVectorStore()
    m = emb.info.model_id
    await store.upsert([
        _row("p1", "Function:r:pay", "charge the credit card payment", m, emb),
        _row("p1", "Function:r:mail", "send newsletter email", m, emb),
        _row("p2", "Function:r:other", "charge the credit card payment", m, emb),
        _row("p1", "Function:r:oldmodel", "charge the credit card payment", "old@1", emb),
    ])  # fmt: skip
    out = await SemanticTools("p1", store, emb).semantic_search("credit card payment", limit=5)
    nodes = [r["node"] for r in out["results"]]
    assert nodes[0] == "Function:r:pay"
    assert "Function:r:other" not in nodes and "Function:r:oldmodel" not in nodes
    assert out["results"][0]["cite"] == "[r/a.php:L3-L9]" and out["evidence"][0]["line_end"] == 9
    assert out["results"][0]["source"] == "facts" and "lead, not proof" in out["notes"][0]
    empty = await SemanticTools("p3", store, emb).semantic_search("x")
    assert empty["results"] == [] and "lma embed" in empty["notes"][-1]


@pytest.mark.parametrize(
    ("args", "msg"),
    [
        (("", None, None, 5), "required"),
        (("x" * 501, None, None, 5), "at most"),
        (("q", "class", None, 5), "level"),
        (("q", None, "a\nb", 5), "repo"),
        (("q", None, None, 0), "limit"),
        (("q", None, None, True), "limit"),
    ],
)
async def test_semantic_search_rejects_bad_input(args: tuple[object, ...], msg: str) -> None:
    with pytest.raises(ValueError, match=msg):
        check_inputs(*args)
    out = await SemanticTools("p", MemoryVectorStore(), HashEmbedder()).semantic_search(*args)  # type: ignore[arg-type]
    assert out["results"] == [] and msg in out["notes"][0]


async def test_semantic_search_is_registered_but_not_in_the_demo_slice() -> None:
    from mcp.server.fastmcp.exceptions import ToolError

    from lma.mcp_server.server import ALL_TOOLS, DEMO_TOOLS, build_server

    assert "semantic_search" in ALL_TOOLS and "semantic_search" not in DEMO_TOOLS
    server = build_server("demo", ["semantic_search"])
    listed = {t.name for t in await server.list_tools()}
    assert listed == {"semantic_search"}
    assert {t.name for t in await build_server("demo", DEMO_TOOLS).list_tools()} == set(DEMO_TOOLS)
    for bad in ({"query": ""}, {"query": "x", "level": "class"}, {"query": "x", "limit": 51}):
        with pytest.raises(ToolError):
            await server.call_tool("semantic_search", bad)
