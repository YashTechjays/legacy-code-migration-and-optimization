"""recall@k by file: semantic_search vs search_code on lma/evals/semantic_queries.yaml.

A query is a hit for a tool when any expected file is among the first k distinct files
the tool returns. Both tools run in-process on the same graph; no model is called (the
embedding model is local). Run: `uv run python -m lma.evals.semantic_recall [--k 5]`.
Needs `lma embed -p <project>` first for each project in the file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
from pathlib import Path
from typing import Any

import psycopg
import yaml

from lma.config import postgres_dsn
from lma.summarise.embed import Embedder, HashEmbedder, local_embedder
from lma.summarise.vectors import MemoryVectorStore, PostgresVectorStore, VectorRow

QUERIES = Path(__file__).with_name("semantic_queries.yaml")


def ranked_files_search_code(out: dict[str, Any]) -> list[str]:
    res = out.get("results") or {}
    items = [*(res.get("symbols") or []), *(res.get("source_matches") or [])]
    return _distinct(f"{i['repo']}/{i['path']}" for i in items if i.get("repo") and i.get("path"))


def ranked_files_semantic(out: dict[str, Any]) -> list[str]:
    files = []
    for r in out.get("results") or []:
        cite = r.get("cite") or ""
        if cite.startswith("[") and ":L" in cite:
            files.append(cite[1:].rsplit(":L", 1)[0])
    return _distinct(files)


def _distinct(items: Any) -> list[str]:
    seen: list[str] = []
    for x in items:
        if x not in seen:
            seen.append(x)
    return seen


def hit_at(files: list[str], expect: list[str], k: int) -> int | None:
    """1-based rank of the first expected file within the first k files, else None."""
    for i, f in enumerate(files[:k], 1):
        if f in expect:
            return i
    return None


class RandomQuery:
    """Negative control: the stored vectors, but each question becomes a random direction.
    Recall should collapse; if it does not, the scorer (not the model) is doing the work."""

    def __init__(self, inner: Embedder, seed: int = 7) -> None:
        self.info, self.inner, self.rng = inner.info, inner, random.Random(seed)  # noqa: S311 - not crypto

    def passages(self, texts: list[str]) -> list[list[float]]:
        return self.inner.passages(texts)

    def query(self, text: str) -> list[float]:
        return [self.rng.gauss(0, 1) for _ in range(self.info.dim)]


async def _bow_store(project: str, model: str, bow: HashEmbedder) -> MemoryVectorStore:
    """Ablation: the SAME document texts, ranked by bag-of-words cosine (no model)."""
    from lma.config import get_settings, postgres_dsn

    out = MemoryVectorStore()
    async with await psycopg.AsyncConnection.connect(postgres_dsn(get_settings())) as conn:
        cur = await conn.execute(
            "SELECT node_id, level, source, content_hash, repo, path, line_start, line_end, text"
            " FROM lma_embeddings WHERE project = %s AND model = %s",
            (project, model),
        )
        rows = await cur.fetchall()
    vecs = bow.passages([r[8] for r in rows])
    await out.upsert([
        VectorRow(project, r[0], bow.info.model_id, r[1], r[2], r[3], r[4], r[5], r[6], r[7],
                  r[8], v)
        for r, v in zip(rows, vecs, strict=True)
    ])  # fmt: skip
    return out


async def run(k: int = 5, path: Path = QUERIES, control: str = "none") -> dict[str, Any]:
    from lma.config import get_settings
    from lma.graph.store import GraphStore
    from lma.mcp_server.tools import GraphTools

    queries = yaml.safe_load(await asyncio.to_thread(path.read_text))["queries"]
    s = get_settings()
    store = GraphStore.from_settings(s)
    local = local_embedder(s.lma_embed_model, s.lma_embed_cache)
    bow = HashEmbedder(dim=8192)
    bow_stores: dict[str, MemoryVectorStore] = {}
    rows = []
    try:
        for q in queries:
            if control == "random":
                tools = GraphTools(store, q["project"], embedder=RandomQuery(local),
                                   vectors=PostgresVectorStore(postgres_dsn(s)))  # fmt: skip
            elif control == "bow":
                if q["project"] not in bow_stores:
                    bow_stores[q["project"]] = await _bow_store(
                        q["project"], local.info.model_id, bow
                    )
                tools = GraphTools(store, q["project"], embedder=bow,
                                   vectors=bow_stores[q["project"]])  # fmt: skip
            else:
                tools = GraphTools(store, q["project"])
            sc = ranked_files_search_code(await tools.search_code(q["query"]))
            sem_out = await tools.semantic_search(q["query"], limit=30)
            sem = ranked_files_semantic(sem_out)
            rows.append({
                "id": q["id"], "project": q["project"], "query": q["query"],
                "expect": q["expect"],
                "search_code_rank": hit_at(sc, q["expect"], k), "search_code_top": sc[:k],
                "semantic_rank": hit_at(sem, q["expect"], k), "semantic_top": sem[:k],
                "semantic_sources": [r["source"] for r in sem_out.get("results", [])[:k]],
                "semantic_notes": sem_out.get("notes", [])[2:],
            })  # fmt: skip
    finally:
        await store.close()
    n = len(rows)
    for r in rows:
        r["either_rank"] = r["search_code_rank"] or r["semantic_rank"]

    def recall(key: str, project: str | None = None) -> float:
        sel = [r for r in rows if project in (None, r["project"])]
        return round(sum(r[key] is not None for r in sel) / len(sel), 3) if sel else 0.0

    def mrr(key: str) -> float:
        return round(sum(1 / r[key] for r in rows if r[key]) / n, 3) if n else 0.0

    projects = sorted({r["project"] for r in rows})
    return {
        "k": k,
        "control": control,
        "model": local.info.__dict__ if control != "bow" else bow.info.__dict__,
        "queries": n,
        "recall": {
            "search_code": recall("search_code_rank"),
            "semantic_search": recall("semantic_rank"),
            "either": recall("either_rank"),
        },
        "mrr_at_k": {
            "search_code": mrr("search_code_rank"),
            "semantic_search": mrr("semantic_rank"),
        },
        "by_project": {
            p: {
                "search_code": recall("search_code_rank", p),
                "semantic_search": recall("semantic_rank", p),
                "queries": sum(r["project"] == p for r in rows),
            }
            for p in projects
        },
        "rows": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--queries", type=Path, default=QUERIES)
    ap.add_argument("--out", type=Path)
    ap.add_argument(
        "--control",
        choices=["none", "random", "bow"],
        default="none",
        help="random: random query vectors (negative control); bow: same texts, "
        "bag-of-words cosine instead of the model (ablation)",
    )
    a = ap.parse_args()
    res = asyncio.run(run(a.k, a.queries, a.control))
    if a.out:
        a.out.write_text(json.dumps(res, indent=1))
    for r in res["rows"]:
        print(
            f"{r['id']:<22} search_code {r['search_code_rank']!s:<5} semantic {r['semantic_rank']}"
        )
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
