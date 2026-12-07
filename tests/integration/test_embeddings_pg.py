"""Needs `make up` (Postgres with pgvector). Uses throwaway project ids in lma_embeddings and
deletes them afterwards. The second test uses the real local model if its weights are in
LMA_EMBED_CACHE (`lma embed --download`), else it is skipped."""

from __future__ import annotations

import uuid

import pytest

from lma.config import get_settings, postgres_dsn
from lma.mcp_server.semantic_tools import SemanticTools
from lma.summarise.embed import EmbedderUnavailable, HashEmbedder, local_embedder
from lma.summarise.embed_docs import Doc, embed_project
from lma.summarise.vectors import PostgresVectorStore

pytestmark = pytest.mark.integration

DOCS = [
    Doc("Function:r:charge", "function", "facts", "charge the credit card for the order",
        "r", "pay.php", 3, 9),
    Doc("Function:r:mail", "function", "summary", "send the newsletter email to subscribers",
        "r", "mail.php", 1, 4),
    Doc("File:r:tax.php", "file", "facts", "tax rate by country and zone", "r", "tax.php", 1, 1),
]  # fmt: skip


async def test_pgvector_store_incremental_search_and_isolation() -> None:
    store = PostgresVectorStore(postgres_dsn(get_settings()))
    p1, p2 = f"emb-it-{uuid.uuid4().hex[:8]}", f"emb-it-{uuid.uuid4().hex[:8]}"
    emb = HashEmbedder()
    try:
        first = await embed_project(p1, DOCS, store, emb)
        assert (first.embedded, first.unchanged) == (3, 0)
        again = await embed_project(p1, DOCS, store, emb)
        assert (again.embedded, again.unchanged, again.deleted) == (0, 3, 0)
        await embed_project(p2, DOCS[:1], store, emb)

        out = await SemanticTools(p1, store, emb).semantic_search("credit card order", limit=2)
        assert out["results"][0]["node"] == "Function:r:charge"
        assert out["evidence"][0]["cite"] == "[r/pay.php:L3-L9]"
        only_files = await SemanticTools(p1, store, emb).semantic_search("tax", level="file")
        assert [r["node"] for r in only_files["results"]] == ["File:r:tax.php"]
        other = await store.search(p2, emb.info.model_id, emb.query("newsletter"), 10)
        assert [h.row.node_id for h in other] == ["Function:r:charge"]  # p2 sees only its row

        edited = [DOCS[0], Doc(**{**DOCS[1].__dict__, "text": "send a weekly newsletter"})]
        third = await embed_project(p1, edited, store, emb)
        assert (third.embedded, third.unchanged, third.deleted) == (1, 1, 1)
        stats = await store.stats(p1)
        assert stats == {emb.info.model_id: {"function/facts": 1, "function/summary": 1}}
    finally:
        await store.delete_project(p1)
        await store.delete_project(p2)
    assert await store.hashes(p1, emb.info.model_id) == {}


async def test_local_model_ranks_by_meaning_not_words() -> None:
    s = get_settings()
    try:
        emb = local_embedder(s.lma_embed_model, s.lma_embed_cache)
    except EmbedderUnavailable:
        pytest.skip("local embedding model not downloaded (lma embed --download)")
    assert emb.info.dim == 384 and len(emb.info.sha256) == 64
    store = PostgresVectorStore(postgres_dsn(s))
    p = f"emb-it-{uuid.uuid4().hex[:8]}"
    try:
        await embed_project(p, DOCS, store, emb)
        # no word in common with the best document: only the model can match these
        q = "take money from a buyer"
        out = await SemanticTools(p, store, emb).semantic_search(q, limit=3)
        assert out["results"][0]["node"] == "Function:r:charge"
        assert emb.info.model_id in out["notes"][0]
        # negative control: word overlap alone cannot find it (all scores 0)
        bow = HashEmbedder()
        await embed_project(p, DOCS, store, bow)
        control = await SemanticTools(p, store, bow).semantic_search(q, limit=3)
        assert {r["score"] for r in control["results"]} == {0.0}
    finally:
        await store.delete_project(p)
