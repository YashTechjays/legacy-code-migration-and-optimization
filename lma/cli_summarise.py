"""CLI for hierarchical summaries and the feature mapper: `lma summarise`, `lma features`
(registered on the main app in lma/cli.py with one line)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from lma.config import get_settings, postgres_dsn
from lma.gateway.base import GatewayError
from lma.gateway.claude_code import AuthError

console = Console()
REPO_ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = REPO_ROOT / "runs"

WorkerOpt = Annotated[
    str,
    typer.Option(
        help="claude (Agent SDK, local login) | gateway (needs --model "
        "provider:name) | none (cache only, no model calls)"
    ),
]
ModelOpt = Annotated[str | None, typer.Option(help="model name (default LMA_DEFAULT_MODEL)")]
EffortOpt = Annotated[str, typer.Option(help="effort for the claude worker")]
MaxCallsOpt = Annotated[int, typer.Option(help="step cap: model calls in this run")]
MaxCostOpt = Annotated[float, typer.Option(help="cost cap in USD for this run")]


def _summariser(worker: str, model: str | None, effort: str) -> tuple[Any, str]:
    s = get_settings()
    if worker == "none":
        return None, model or s.lma_default_model
    if worker == "claude":
        from lma.agents.workers.claude_oneshot import ClaudeOneShot

        w = ClaudeOneShot(s, model=model, effort=effort)
        for msg in w.prepare():
            console.print(f"[yellow]{escape(msg)}[/]")
        return w, w.model
    if worker == "gateway":
        from lma.gateway.routes import resolve_route
        from lma.summarise.model import GatewayOneShot

        if not model:
            raise typer.BadParameter("--worker gateway needs --model provider:name")
        g = GatewayOneShot(resolve_route(model))
        return g, g.model
    raise typer.BadParameter("--worker must be claude, gateway or none")


async def _graph(project: str) -> Any:
    from lma.graph.store import GraphStore
    from lma.summarise.graphview import ProjectGraph

    store = GraphStore.from_settings(get_settings())
    try:
        nodes, edges = await store.export_project(project)
    finally:
        await store.close()
    if not nodes:
        raise typer.BadParameter(f"project {project!r} has no graph; run `lma ingest` first")
    return ProjectGraph.from_export(project, nodes, edges)


def _stem(kind: str, project: str) -> str:
    return f"{kind}-{project}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"


def _event(kind: str, data: dict[str, Any]) -> None:
    if kind == "call":
        what = data.get("unit") or data.get("feature")
        cost = data.get("cost_usd")
        extra = f" '{data['name']}'" if data.get("name") else ""
        kept = data.get("claims", data.get("rules"))
        console.print(
            f"[dim]  model {escape(str(what))}{escape(extra)}: kept {kept}"
            f", dropped {data.get('dropped')}, ${cost if cost is not None else '?'}[/]"
        )


def register(app: typer.Typer) -> None:
    @app.command()
    def summarise(
        target: Annotated[Path, typer.Argument(exists=True, help="target folder or manifest")],
        repo: Annotated[str | None, typer.Option(help="only this repo")] = None,
        path: Annotated[str | None, typer.Option(help="only files under this path prefix")] = None,
        max_level: Annotated[str, typer.Option(help="function | file | module | repo")] = "repo",
        worker: WorkerOpt = "claude",
        model: ModelOpt = None,
        effort: EffortOpt = "low",
        max_calls: MaxCallsOpt = 200,
        max_cost: MaxCostOpt = 2.0,
        concurrency: int = 4,
    ) -> None:
        """Bottom-up summaries (function -> file -> module -> repo), cached by content hash,
        prompt version and model; every claim cites lines the model was shown."""
        from lma.ingest.manifest import discover_manifest
        from lma.summarise.cache import PostgresSummaryStore
        from lma.summarise.engine import Caps, SummaryRun
        from lma.summarise.units import LEVELS

        if max_level not in LEVELS:
            raise typer.BadParameter(f"--max-level must be one of {LEVELS}")
        s = get_settings()
        project = discover_manifest(target, s.lma_workspace_root).project
        summariser, model_name = _summariser(worker, model, effort)
        caps = Caps(max_calls=max_calls, max_cost_usd=max_cost, concurrency=concurrency)

        async def go() -> Any:
            g = await _graph(project)
            run = SummaryRun(
                g,
                PostgresSummaryStore(postgres_dsn(s)),
                summariser,
                model_name=model_name,
                caps=caps,
                on_event=_event,
            )
            await run.run(repo, path, max_level)
            return run

        try:
            run = asyncio.run(go())
        except AuthError as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e
        st = run.stats
        t = Table(title=f"summaries for {project} (model {model_name})")
        for col in ("level", "hit", "call", "skipped", "failed"):
            t.add_column(col)
        for level, d in st.by_level.items():
            skipped = sum(v for k, v in d.items() if k not in ("hit", "call", "failed"))
            t.add_row(
                level,
                str(d.get("hit", 0)),
                str(d.get("call", 0)),
                str(skipped),
                str(d.get("failed", 0)),
            )
        console.print(t)
        console.print(
            f"units {st.units}, cache hits {st.hits}, model calls {st.calls} "
            f"(hit rate {st.hit_rate}), cost ${st.cost_usd:.4f}"
            f"{f' (+{st.calls_without_cost} unpriced calls)' if st.calls_without_cost else ''}"
            f", claims kept {st.claims_kept} / dropped {st.claims_dropped}, redactions "
            f"{st.redactions}, {st.seconds}s"
        )
        if st.skipped_cap:
            console.print(f"[yellow]{st.skipped_cap} units skipped by the caps[/]")
        for err in st.errors[:5]:
            console.print(f"[red]{escape(err)}[/]")
        RUNS_DIR.mkdir(exist_ok=True)
        stem = _stem("summaries", project)
        report = {
            "project": project,
            "model": model_name,
            "worker": worker,
            "filters": {"repo": repo, "path": path, "max_level": max_level},
            "caps": caps.__dict__,
            "stats": st.as_dict(),
            "summaries": run.results,
        }
        (RUNS_DIR / f"{stem}.json").write_text(json.dumps(report, indent=1, default=str))
        console.print(f"report: {RUNS_DIR / (stem + '.json')}")

    @app.command()
    def features(
        project: Annotated[str, typer.Option("--project", "-p", envvar="LMA_PROJECT")],
        worker: WorkerOpt = "claude",
        model: ModelOpt = None,
        effort: EffortOpt = "low",
        max_features: Annotated[int | None, typer.Option(help="name at most N features")] = None,
        kind: Annotated[
            str | None, typer.Option(help="name only this cluster kind (feature | plugin)")
        ] = None,
        max_calls: MaxCallsOpt = 100,
        max_cost: MaxCostOpt = 2.0,
        concurrency: int = 4,
        write: Annotated[bool, typer.Option(help="write Feature nodes onto the graph")] = True,
        expect: Annotated[Path | None, typer.Option(exists=True, help="expectations YAML")] = None,
        truth: Annotated[
            Path | None, typer.Option(exists=True, help="ground truth YAML to score against")
        ] = None,
        mapper: Annotated[
            str, typer.Option(help="v2 | v1 (D27) | no-cutoff | no-prefix | no-plugins")
        ] = "v2",
    ) -> None:
        """Feature mapper: cluster entry points + their call/DB closure (deterministic),
        then name each feature and write cited business rules (model)."""
        from lma.graph.store import GraphStore
        from lma.summarise.cache import PostgresSummaryStore
        from lma.summarise.engine import Caps
        from lma.summarise.expect import check, load_spec
        from lma.summarise.feature_score import load_truth, score
        from lma.summarise.feature_store import write_features
        from lma.summarise.features import VARIANTS, map_features
        from lma.summarise.naming import FeatureNamer
        from lma.summarise.unreached import disk_texts

        if mapper not in VARIANTS:
            raise typer.BadParameter(f"--mapper must be one of {sorted(VARIANTS)}")

        s = get_settings()
        summariser, model_name = _summariser(worker, model, effort)
        caps = Caps(max_calls=max_calls, max_cost_usd=max_cost, concurrency=concurrency)

        async def go() -> Any:
            g = await _graph(project)
            fm = map_features(g, VARIANTS[mapper], disk_texts(g))
            namer = FeatureNamer(
                g,
                PostgresSummaryStore(postgres_dsn(s)),
                summariser,
                model_name=model_name,
                caps=caps,
                on_event=_event,
            )
            named = await namer.name_all(fm, max_features, kind)
            written = None
            if write:
                store = GraphStore.from_settings(s)
                try:
                    written = await write_features(store, g, named)
                finally:
                    await store.close()
            return g, fm, named, namer.stats, written

        try:
            g, fm, named, st, written = asyncio.run(go())
        except (AuthError, GatewayError) as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e
        t = Table(title=f"features for {project}")
        for col in ("feature", "name", "entries", "members", "rules", "dropped", "status"):
            t.add_column(col)
        for n in named:
            t.add_row(
                escape(n.cluster.id),
                escape(n.name),
                str(len(n.cluster.entries)),
                str(len(n.cluster.members)),
                str(len(n.rules)),
                str(len(n.dropped)),
                n.status,
            )
        console.print(t)
        kinds: dict[str, int] = {}
        for w in fm.unreached_why.values():
            kinds[w.kind] = kinds.get(w.kind, 0) + 1
        n_plugin = sum(c.kind == "plugin" for c in fm.clusters)
        console.print(
            f"mapper {fm.mapper}: entry points {fm.entry_count} -> groups {fm.group_count} -> "
            f"{len(fm.clusters)} clusters ({n_plugin} plug-in families); in no cluster: "
            f"{len(fm.unreached)} {kinds or '(no reasons: v1)'}"
        )
        console.print(
            f"model calls {st.calls}, cache hits {st.hits} (hit rate {st.hit_rate}), cost "
            f"${st.cost_usd:.4f}, rules kept {st.rules_kept} / dropped {st.rules_dropped}, "
            f"member summaries used {st.used_summaries}, source slices {st.used_source}"
        )
        if written:
            console.print(f"[green]graph:[/] {written}")
        for err in st.errors[:5]:
            console.print(f"[red]{escape(err)}[/]")
        checks = []
        if expect is not None:
            checks = check(g, fm, load_spec(expect), named)
            passed = sum(c.ok for c in checks)
            for c in checks:
                if not c.ok:
                    console.print(f"[red]FAIL[/] {escape(c.name)}: {escape(c.detail)}")
            console.print(f"expectations: {passed}/{len(checks)} passed")
        scored = None
        if truth is not None:
            scored = score(fm, load_truth(truth))
            keys = ("purity", "wrong_merges", "pair_precision", "pair_recall",
                    "function_coverage", "function_precision", "unreached_kind_accuracy",
                    "plugin_family_accuracy")  # fmt: skip
            console.print("truth: " + ", ".join(f"{k} {scored[k]}" for k in keys))
        RUNS_DIR.mkdir(exist_ok=True)
        stem = _stem("features", project)
        report = {
            "project": project,
            "mapper": fm.mapper,
            "score": scored,
            "model": model_name,
            "worker": worker,
            "entry_points": fm.entry_count,
            "groups": fm.group_count,
            "stats": {**st.__dict__, "hit_rate": st.hit_rate},
            "graph": written,
            "unreached": fm.unreached,
            "unreached_why": {f: w.__dict__ for f, w in sorted(fm.unreached_why.items())},
            "features": [
                {
                    "id": n.cluster.id,
                    "name": n.name,
                    "description": n.description,
                    "kind": n.cluster.kind,
                    "status": n.status,
                    "entries": [e.id for e in n.cluster.entries],
                    "members": sorted(n.cluster.members),
                    "rule": n.cluster.rule,
                    "rules": n.rules,
                    "unknowns": n.unknowns,
                    "dropped_rules": n.dropped,
                    "calls_features": n.cluster.calls_features,
                    "loads_plugins": n.cluster.loads_plugins,
                    "loaded_by_features": n.cluster.loaded_by_features,
                    "loaders": n.cluster.loaders,
                    "unresolved": n.cluster.unresolved,
                }
                for n in named
            ],
            "expectations": [c.__dict__ for c in checks],
        }
        (RUNS_DIR / f"{stem}.json").write_text(json.dumps(report, indent=1, default=str))
        console.print(f"report: {RUNS_DIR / (stem + '.json')}")

    @app.command()
    def embed(
        project: Annotated[str, typer.Option("--project", "-p", envvar="LMA_PROJECT")],
        download: Annotated[
            bool, typer.Option(help="fetch the model weights once (else: offline, local only)")
        ] = False,
    ) -> None:
        """Embed summaries, feature nodes and graph facts cards with a LOCAL model into
        Postgres (pgvector, table lma_embeddings). Incremental: only changed text is
        re-embedded. Used by the MCP tool semantic_search."""
        import time

        from lma.graph.store import GraphStore
        from lma.summarise.cache import PostgresSummaryStore
        from lma.summarise.embed import EmbedderUnavailable, local_embedder
        from lma.summarise.embed_docs import build_docs, embed_project
        from lma.summarise.vectors import PostgresVectorStore

        s = get_settings()
        t0 = time.monotonic()
        try:
            embedder = local_embedder(s.lma_embed_model, s.lma_embed_cache, download=download)
        except EmbedderUnavailable as e:
            console.print(f"[red]{escape(str(e))}[/]")
            raise typer.Exit(2) from e

        async def go() -> Any:
            g = await _graph(project)
            summaries = await PostgresSummaryStore(postgres_dsn(s)).list_current(project)
            store = GraphStore.from_settings(s)
            try:
                rows = await store.query(
                    "MATCH (f:Feature {project_id: $p}) RETURN properties(f) AS f ORDER BY f.id",
                    p=project,
                )
            finally:
                await store.close()
            docs, redactions = build_docs(g, summaries, [r["f"] for r in rows])
            vectors = PostgresVectorStore(postgres_dsn(s))
            st = await embed_project(project, docs, vectors, embedder)
            st.redactions = redactions
            return st

        st = asyncio.run(go())
        info = embedder.info
        seconds = round(time.monotonic() - t0, 1)
        console.print(
            f"model {info.name} ({info.source}, {info.library}, {info.file} sha256 "
            f"{info.sha256[:16]}..., dim {info.dim})"
        )
        console.print(
            f"documents {st.documents}: embedded {st.embedded}, unchanged {st.unchanged}, "
            f"deleted {st.deleted}, redactions {st.redactions}, {seconds}s"
        )
        by = ", ".join(f"{k} {v}" for k, v in sorted(st.by_source.items()))
        console.print(f"by level/source: {by}")
        RUNS_DIR.mkdir(exist_ok=True)
        stem = _stem("embed", project)
        report = {
            "project": project, "model": info.__dict__, "model_id": info.model_id,
            "stats": st.__dict__, "seconds": seconds,
        }  # fmt: skip
        (RUNS_DIR / f"{stem}.json").write_text(json.dumps(report, indent=1, default=str))
        console.print(f"report: {RUNS_DIR / (stem + '.json')}")
