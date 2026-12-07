"""Feature mapper, model part: name each deterministic cluster and write its business rules.

The model sees the cluster's entry points, tables, HTTP links, unresolved edges, and for each
member either its current summary (hierarchical summaries, when `lma summarise` ran) or a
capped slice of its source. Rules must cite lines the model was shown; the rest are
dropped and listed in the run report, never written to the graph. Shared-code clusters and
`--worker none` runs get a deterministic name and no rules.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lma.gateway.base import GatewayError
from lma.gateway.claude_code import AuthError
from lma.gateway.injection import annotate
from lma.gateway.redact import redact
from lma.summarise.cache import Entry, SummaryStore, cache_key, digest
from lma.summarise.citations import Spans, check_output
from lma.summarise.engine import Budget, Caps, SourceReader, disk_reader
from lma.summarise.features import Cluster, FeatureMap, own_tables
from lma.summarise.graphview import ProjectGraph
from lma.summarise.model import Summariser
from lma.summarise.prompts import FEATURE_PROMPT_VERSION, FEATURE_SYSTEM, render_child

MAX_MEMBERS_SHOWN = 25
MAX_SOURCE_PER_MEMBER = 60
MAX_SOURCE_TOTAL = 400


@dataclass
class Named:
    cluster: Cluster
    name: str
    description: str
    rules: list[dict[str, str]] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    dropped: list[dict[str, str]] = field(default_factory=list)
    named_by: str = "deterministic"
    status: str = "ok"  # ok | hit | skipped_cap | failed | deterministic


@dataclass
class NamingStats:
    features: int = 0
    hits: int = 0
    calls: int = 0
    cost_usd: float = 0.0
    calls_without_cost: int = 0
    skipped_cap: int = 0
    failed: int = 0
    rules_kept: int = 0
    rules_dropped: int = 0
    redactions: int = 0
    used_summaries: int = 0
    used_source: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def hit_rate(self) -> float | None:
        looked = self.hits + self.calls
        return round(self.hits / looked, 3) if looked else None


def default_name(c: Cluster) -> str:
    if c.kind == "shared":
        return f"Shared code in {c.repo}"
    if c.kind == "plugin":
        return f"Plug-ins in {c.plugin_dir}"
    p = c.primary
    return p.name if p else c.id


def default_description(g: ProjectGraph, c: Cluster) -> str:
    reads, writes = own_tables(g, c.members)
    parts = [f"{len(c.entries)} entry point(s)", f"{len(c.members)} function(s)"]
    if writes:
        parts.append("writes " + ", ".join(sorted(writes)))
    if reads:
        parts.append("reads " + ", ".join(sorted(reads)))
    return "; ".join(parts) + " (deterministic, not named by a model)."


class FeatureNamer:
    def __init__(
        self,
        graph: ProjectGraph,
        store: SummaryStore,
        model: Summariser | None,
        *,
        model_name: str,
        caps: Caps | None = None,
        reader: SourceReader | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.g = graph
        self.store = store
        self.model = model
        self.model_name = model_name
        self.budget = Budget(caps or Caps())
        self.reader = reader or disk_reader(graph.repo_roots())
        self.hashes = graph.file_hashes()
        self.stats = NamingStats()
        self.on_event = on_event or (lambda _e, _d: None)

    def _source(self, fid: str, budget_left: int) -> tuple[str, str | None, int]:
        """(rendered source, cite, lines used) for one member; '' if unreadable or stale."""
        n = self.g.nodes[fid]
        repo, path = str(n.get("repo")), str(n.get("path"))
        data = self.reader(repo, path)
        if data is None:
            return "", None, 0
        expected = self.hashes.get((repo, path))
        if expected and hashlib.sha256(data).hexdigest() != expected:
            return "", None, 0
        lines = data.decode("utf-8", errors="replace").splitlines()
        a = max(1, int(n.get("line_start") or 1))
        b = min(
            len(lines), int(n.get("line_end") or a), a + min(MAX_SOURCE_PER_MEMBER, budget_left) - 1
        )
        if b < a:
            return "", None, 0
        raw = "\n".join(lines[a - 1 : b])
        shown = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(a, b + 1))
        shown, _ = annotate(raw, shown, a)
        return shown, f"[{repo}/{path}:L{a}-L{b}]", b - a + 1

    async def prompt(self, c: Cluster) -> tuple[str, Spans, int, int]:
        spans = Spans()
        out: list[str] = [f"Feature {c.id} (found deterministically: {'; '.join(c.rule)}).", ""]
        if c.kind == "plugin":
            out.append("Plug-in family: no entry point of its own. Loaded at runtime by:")
            for raw, lcite in c.loaders:
                what = "the files it runs are configuration"
                out.append(f"  - UNRESOLVED dynamic include {raw} {lcite}: {what}")
                spans.add_cite(lcite)
            for other in c.loaded_by_features[:10]:
                out.append(f"  - may be loaded by feature {other} (candidate, not a resolved call)")
        out.append("Entry points:")
        for ep in c.entries:
            sched = f" schedule {ep.schedule}" if ep.schedule else ""
            out.append(f"  - {ep.kind} {ep.name}{sched} {ep.cite or ''}")
            spans.add_cite(ep.cite)
        reads, writes = own_tables(self.g, c.members)
        for label, tables in (("writes", writes), ("reads", reads)):
            for t, ct in sorted(tables.items()):
                out.append(f"  - {label} table {t} {ct or ''}")
                spans.add_cite(ct)
        shared_tables = sorted((set(c.reads) | set(c.writes)) - set(reads) - set(writes))
        if shared_tables:
            out.append(f"  - via shared code also touches: {', '.join(shared_tables[:20])}")
        for ep_id, ct in c.http_out:
            out.append(f"  - calls over HTTP: {self.g.name(ep_id)} ({ep_id}) {ct or ''}")
            spans.add_cite(ct)
        for other in c.called_by_features:
            out.append(f"  - is called over HTTP by feature {other}")
        for src, raw, ct in c.unresolved:
            out.append(f"  - UNRESOLVED dynamic call `{raw}` in {src} {ct or ''}: target unknown")
            spans.add_cite(ct)
        for k, ck in sorted(c.config.items())[:15]:
            out.append(f"  - uses config/session key {k} {ck or ''}")
            spans.add_cite(ck)
        members = sorted(c.members, key=lambda f: (f not in c.handlers, f))
        out += ["", "Code (handlers first):"]
        used_summary = used_source = 0
        lines_left = MAX_SOURCE_TOTAL
        for fid in members[:MAX_MEMBERS_SHOWN]:
            entry = await self.store.current(self.g.project, fid)
            if entry is not None:
                spans.add_cite(str(entry.data.get("cite") or ""))
                for cl in entry.data.get("claims") or []:
                    spans.add_cite(str(cl.get("cite") or ""))
                out.append(render_child(fid, entry.data))
                used_summary += 1
                continue
            if lines_left <= 0:
                out.append(f"- {fid} {self.g.node_cite(fid) or ''} (source not shown: budget)")
                continue
            src, ct, used = self._source(fid, lines_left)
            if not src:
                out.append(f"- {fid} (source unavailable or stale)")
                continue
            lines_left -= used
            spans.add_cite(ct)
            out.append(f"- {fid} {ct}:\n{src}")
            used_source += 1
        if len(members) > MAX_MEMBERS_SHOWN:
            out.append(f"({len(members) - MAX_MEMBERS_SHOWN} more functions not shown)")
        return "\n".join(out) + "\n", spans, used_summary, used_source

    async def name(self, c: Cluster) -> Named:
        self.stats.features += 1
        base = Named(c, default_name(c), default_description(self.g, c), status="deterministic")
        if c.kind == "shared":
            return base
        text, spans, n_sum, n_src = await self.prompt(c)
        key = cache_key(
            self.g.project,
            FEATURE_PROMPT_VERSION,
            self.model_name,
            digest({"id": c.id, "prompt": text}),
        )
        hit = await self.store.get(key)
        if hit is not None:
            self.stats.hits += 1
            await self.store.set_current(self.g.project, c.id, key, "feature")
            return self._named(c, hit.data, "hit")
        if self.model is None:
            return base
        if not self.budget.admit():
            self.stats.skipped_cap += 1
            base.status = "skipped_cap"
            return base
        self.stats.used_summaries += n_sum
        self.stats.used_source += n_src
        red = redact(text)
        self.stats.redactions += red.count
        try:
            comp = await self.model.complete(FEATURE_SYSTEM, red.text)
        except AuthError:
            raise
        except (GatewayError, OSError, RuntimeError) as e:
            self.stats.failed += 1
            self.stats.errors.append(f"{c.id}: {type(e).__name__}: {str(e)[:200]}")
            base.status = "failed"
            return base
        self.stats.calls += 1
        self.budget.charge(comp.cost_usd)
        if comp.cost_usd is None:
            self.stats.calls_without_cost += 1
        else:
            self.stats.cost_usd += comp.cost_usd
        checked = check_output(comp.text, spans, claims_key="rules")
        if checked.parse_error or not (checked.name or checked.summary):
            self.stats.failed += 1
            self.stats.errors.append(f"{c.id}: {checked.parse_error or 'empty answer'}")
            base.status = "failed"
            return base
        data = {
            **checked.as_dict(),
            "model": comp.model,
            "prompt_version": FEATURE_PROMPT_VERSION,
            "redactions": red.count,
        }
        await self.store.put(
            Entry(
                key=key,
                project=self.g.project,
                node_id=c.id,
                level="feature",
                model=self.model_name,
                prompt_version=FEATURE_PROMPT_VERSION,
                content_hash=None,
                data=data,
                cost_usd=comp.cost_usd,
            )
        )
        await self.store.set_current(self.g.project, c.id, key, "feature")
        named = self._named(c, data, "ok")
        self.on_event(
            "call",
            {
                "feature": c.id,
                "name": named.name,
                "rules": len(named.rules),
                "dropped": len(named.dropped),
                "cost_usd": comp.cost_usd,
            },
        )
        return named

    def _named(self, c: Cluster, data: dict[str, Any], status: str) -> Named:
        rules = list(data.get("claims") or [])
        dropped = list(data.get("dropped") or [])
        self.stats.rules_kept += len(rules)
        self.stats.rules_dropped += len(dropped)
        return Named(
            cluster=c,
            name=str(data.get("name") or default_name(c)),
            description=str(data.get("summary") or default_description(self.g, c)),
            rules=rules,
            unknowns=list(data.get("unknowns") or []),
            dropped=dropped,
            named_by=str(data.get("model") or self.model_name),
            status=status,
        )

    async def name_all(
        self, fm: FeatureMap, max_features: int | None = None, kind: str | None = None
    ) -> list[Named]:
        """Name the clusters in order; `max_features` / `kind` limit which ones go to the
        model (the rest keep a deterministic name, status not_named)."""
        sem = asyncio.Semaphore(max(1, self.budget.caps.concurrency))

        async def one(i: int, c: Cluster) -> Named:
            skip = (max_features is not None and i >= max_features) or (
                kind is not None and c.kind != kind
            )
            if skip and c.kind != "shared":
                self.stats.features += 1
                return Named(c, default_name(c), default_description(self.g, c), status="not_named")
            async with sem:
                return await self.name(c)

        return list(await asyncio.gather(*(one(i, c) for i, c in enumerate(fm.clusters))))
