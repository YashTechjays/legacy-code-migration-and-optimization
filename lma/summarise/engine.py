"""Bottom-up summaries over the graph, cached, capped, redacted, cited.

Order: every function-level unit first, then files, modules, repos; a parent is summarised
from its children's summaries (never from raw code), so a parent whose children are
missing is skipped too. For each unit:

1. Build the prompt from graph facts (+ source for function-level units). Source must
   match the ingested file (sha256 vs the File node's content_hash); otherwise the unit is
   `stale` and skipped, because citations would point at the wrong lines.
2. Cache key = project + prompt version + model + digest of that prompt input. Hit: reuse.
3. Miss: check the caps (model calls, USD), redact secrets, call the model, keep only
   claims whose citation lies inside the spans the model was shown, store the result.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.gateway.base import GatewayError
from lma.gateway.claude_code import AuthError
from lma.gateway.injection import annotate
from lma.gateway.redact import redact
from lma.log import get_logger
from lma.summarise.cache import Entry, SummaryStore, cache_key, digest
from lma.summarise.citations import Spans, check_output
from lma.summarise.graphview import ProjectGraph
from lma.summarise.model import Summariser
from lma.summarise.prompts import (
    SUMMARY_PROMPT_VERSION,
    SUMMARY_SYSTEM,
    render_child,
    render_function,
    render_parent,
)
from lma.summarise.units import LEVELS, Unit, build_units

log = get_logger(__name__)
MAX_SOURCE_LINES = 150
MAX_CHILDREN_SHOWN = 40
SourceReader = Callable[[str, str], bytes | None]


def disk_reader(roots: dict[str, str]) -> SourceReader:
    """Read repo files from the ingested checkout, path-jailed. Read-only."""

    def read(repo: str, path: str) -> bytes | None:
        root = roots.get(repo)
        if root is None:
            return None
        base = Path(root).resolve()
        target = (base / path).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            return None
        return target.read_bytes()

    return read


@dataclass
class Caps:
    max_calls: int = 200
    max_cost_usd: float = 2.0
    concurrency: int = 4


@dataclass
class RunStats:
    units: int = 0
    hits: int = 0
    calls: int = 0
    cost_usd: float = 0.0
    calls_without_cost: int = 0
    skipped_cap: int = 0
    skipped_stale: int = 0
    skipped_children: int = 0
    not_cached: int = 0  # --worker none: no summary in the cache
    failed: int = 0
    redactions: int = 0
    injection_units: list[str] = field(default_factory=list)
    claims_kept: int = 0
    claims_dropped: int = 0
    by_level: dict[str, dict[str, int]] = field(default_factory=dict)
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)

    @property
    def hit_rate(self) -> float | None:
        looked = self.hits + self.calls
        return round(self.hits / looked, 3) if looked else None

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "hit_rate": self.hit_rate}

    def bump(self, level: str, what: str) -> None:
        lv = self.by_level.setdefault(level, {})
        lv[what] = lv.get(what, 0) + 1


class Budget:
    """Step and cost caps shared by concurrent calls. A call is admitted only while both
    caps hold; calls already in flight can overshoot the USD cap by at most
    (concurrency - 1) calls."""

    def __init__(self, caps: Caps) -> None:
        self.caps = caps
        self.started = 0
        self.spent = 0.0

    def admit(self) -> bool:
        if self.started >= self.caps.max_calls or self.spent >= self.caps.max_cost_usd:
            return False
        self.started += 1
        return True

    def charge(self, usd: float | None) -> None:
        self.spent += usd or 0.0


@dataclass
class Prepared:
    prompt: str
    spans: Spans
    content_hash: str | None
    injection_lines: list[int] = field(default_factory=list)
    status: str = "ok"  # ok | stale | missing-source | children
    children: list[str] = field(default_factory=list)


class SummaryRun:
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
        self.caps = caps or Caps()
        self.budget = Budget(self.caps)
        self.reader = reader or disk_reader(graph.repo_roots())
        self.hashes = graph.file_hashes()
        self.results: dict[str, dict[str, Any]] = {}
        self.stats = RunStats()
        self.on_event = on_event or (lambda _e, _d: None)
        self._file_cache: dict[tuple[str, str], bytes | None] = {}

    # ---- inputs ------------------------------------------------------------------------
    def _file(self, repo: str, path: str) -> bytes | None:
        key = (repo, path)
        if key not in self._file_cache:
            self._file_cache[key] = self.reader(repo, path)
        return self._file_cache[key]

    def prepare_function(self, u: Unit) -> Prepared:
        spans = Spans()
        for _, c in u.facts:
            spans.add_cite(c)
        data = self._file(u.repo, u.path or "")
        if data is None:
            return Prepared("", spans, u.content_hash, status="missing-source")
        expected = self.hashes.get((u.repo, u.path or ""))
        if expected and hashlib.sha256(data).hexdigest() != expected:
            return Prepared("", spans, u.content_hash, status="stale")
        lines = data.decode("utf-8", errors="replace").splitlines()
        a = max(1, u.line_start or 1)
        b = min(len(lines), u.line_end or a)
        shown_end = min(b, a + MAX_SOURCE_LINES - 1)
        note = f" (first {MAX_SOURCE_LINES} of {b - a + 1} lines)" if shown_end < b else ""
        raw = "\n".join(lines[a - 1 : shown_end])
        rendered = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(a, shown_end + 1))
        rendered, suspect = annotate(raw, rendered, a)
        # Whole unit shown: its declared span is citeable (the graph counts the empty line
        # after a final newline, splitlines() does not). Truncated: only the lines shown.
        spans.add(u.repo, u.path, a, max(shown_end, u.line_end or a) if not note else shown_end)
        prompt = render_function(u.id, u.kind, u.cite, u.facts, rendered, note)
        content = u.content_hash or expected
        return Prepared(prompt, spans, content, injection_lines=suspect)

    def prepare_parent(self, u: Unit) -> Prepared:
        spans = Spans()
        for _, c in u.facts:
            spans.add_cite(c)
        missing = [c for c in u.children if c not in self.results]
        if missing:
            return Prepared("", spans, u.content_hash, status="children", children=missing)
        shown = u.children[:MAX_CHILDREN_SHOWN]
        blocks = []
        for cid in shown:
            data = self.results[cid]
            spans.add_cite(str(data.get("cite") or ""))
            for c in data.get("claims") or []:
                spans.add_cite(str(c.get("cite") or ""))
            blocks.append(render_child(cid, data))
        prompt = render_parent(
            u.level,
            u.id,
            u.name,
            u.cite,
            u.facts,
            blocks,
            len(u.children) - len(shown),
            u.partial,
        )
        return Prepared(prompt, spans, u.content_hash, children=list(u.children))

    # ---- one unit ----------------------------------------------------------------------
    async def summarise(self, u: Unit) -> None:
        self.stats.units += 1
        prep = self.prepare_function(u) if u.level == "function" else self.prepare_parent(u)
        if prep.status != "ok":
            if prep.status == "children":
                self.stats.skipped_children += 1
            else:
                self.stats.skipped_stale += 1
            self.stats.bump(u.level, prep.status)
            self.on_event("skip", {"unit": u.id, "why": prep.status})
            return
        dig = digest(
            {
                "id": u.id,
                "level": u.level,
                "content_hash": prep.content_hash,
                "partial": u.partial,
                "prompt": prep.prompt,
            }
        )
        key = cache_key(self.g.project, SUMMARY_PROMPT_VERSION, self.model_name, dig)
        hit = await self.store.get(key)
        if hit is not None:
            self.stats.hits += 1
            self.stats.bump(u.level, "hit")
            self.results[u.id] = hit.data
            await self.store.set_current(self.g.project, u.id, key, u.level)
            self.on_event("hit", {"unit": u.id})
            return
        if self.model is None:
            self.stats.not_cached += 1
            self.stats.bump(u.level, "not_cached")
            return
        if not self.budget.admit():
            self.stats.skipped_cap += 1
            self.stats.bump(u.level, "skipped_cap")
            self.on_event("skip", {"unit": u.id, "why": "cap"})
            return
        red = redact(prep.prompt)
        self.stats.redactions += red.count
        if prep.injection_lines:
            self.stats.injection_units.append(u.id)
        try:
            comp = await self.model.complete(SUMMARY_SYSTEM, red.text)
        except AuthError:
            raise  # no login: stop the run instead of failing every unit
        except (GatewayError, OSError, RuntimeError) as e:
            self.stats.failed += 1
            self.stats.bump(u.level, "failed")
            self.stats.errors.append(f"{u.id}: {type(e).__name__}: {str(e)[:200]}")
            return
        self.stats.calls += 1
        self.stats.bump(u.level, "call")
        self.budget.charge(comp.cost_usd)
        if comp.cost_usd is None:
            self.stats.calls_without_cost += 1
        else:
            self.stats.cost_usd += comp.cost_usd
        checked = check_output(comp.text, prep.spans)
        if checked.parse_error or not checked.summary:
            self.stats.failed += 1
            self.stats.bump(u.level, "failed")
            self.stats.errors.append(f"{u.id}: {checked.parse_error or 'empty summary'}")
            return
        self.stats.claims_kept += len(checked.claims)
        self.stats.claims_dropped += len(checked.dropped)
        data = {
            **checked.as_dict(),
            "node": u.id,
            "level": u.level,
            "name": u.name,
            "cite": u.cite,
            "children": prep.children,
            "partial": u.partial,
            "facts": [{"text": t, "cite": c} for t, c in u.facts],
            "injection_lines": prep.injection_lines,
            "redactions": red.count,
            "model": comp.model,
            "prompt_version": SUMMARY_PROMPT_VERSION,
            "created": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        entry = Entry(
            key=key,
            project=self.g.project,
            node_id=u.id,
            level=u.level,
            model=self.model_name,
            prompt_version=SUMMARY_PROMPT_VERSION,
            content_hash=prep.content_hash,
            data=data,
            cost_usd=comp.cost_usd,
        )
        await self.store.put(entry)
        await self.store.set_current(self.g.project, u.id, key, u.level)
        self.results[u.id] = data
        self.on_event(
            "call",
            {
                "unit": u.id,
                "cost_usd": comp.cost_usd,
                "claims": len(checked.claims),
                "dropped": len(checked.dropped),
            },
        )

    # ---- whole run ---------------------------------------------------------------------
    async def run(
        self, repo: str | None = None, path_prefix: str | None = None, max_level: str = "repo"
    ) -> RunStats:
        t0 = time.monotonic()
        units = build_units(self.g, repo, path_prefix)
        sem = asyncio.Semaphore(max(1, self.caps.concurrency))

        async def one(u: Unit) -> None:
            async with sem:
                await self.summarise(u)

        for level in LEVELS[: LEVELS.index(max_level) + 1]:
            await asyncio.gather(*(one(u) for u in units[level]))
            log.info("summary_level_done", level=level, units=len(units[level]))
        self.stats.seconds = round(time.monotonic() - t0, 1)
        return self.stats
