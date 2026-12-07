"""Source adapter interface for Mode B: what differs per legacy language.

The core (lma/modeb/run.py: record, generate, replay, verify, evidence) is the same for
every source. A source adapter supplies:
  - the specs: endpoints from the graph + deterministic source parsing, with their cases;
    endpoints the recorder cannot serve yet carry `unsupported` reasons (gated)
  - the legacy runtime that records them (None when it cannot run here)
  - path facts for the evidence: path label, prompt profile + version, rung 2 note,
    the compare mode, extra skeleton files for the output repo, rule pack guards
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from lma.ingest.manifest import Manifest, RepoSpec
from lma.ir import IRGraph
from lma.modeb.harness import LegacyRuntime
from lma.modeb.spec import EndpointSpec

if TYPE_CHECKING:
    from lma.modeb.run import ModeBConfig

Log = Callable[[str, dict[str, Any]], None]


@dataclass
class Prepared:
    specs: list[EndpointSpec]
    runtime: LegacyRuntime | None  # None: nothing records here (every spec is gated)
    runtime_info: dict[str, Any] = field(default_factory=dict)  # image, label, rung
    report: dict[str, Any] = field(default_factory=dict)  # adapter facts for the run report


class SourceAdapter(Protocol):
    code: str  # B2 | B3
    path_label: str  # "B3 PHP -> FastAPI"
    profile: str  # worker prompt profile (lma.agents.workers.claude_fix.PROFILES)
    prompt_version: str
    tests_note: str  # why rung 2 (existing tests) does not run for the port
    strict: bool  # compare mode (lma.modeb.compare)
    skeleton: ClassVar[dict[str, str]]  # extra files for the output repo

    def prepare(
        self,
        m: Manifest,
        repo: RepoSpec,
        root: Path,
        g: IRGraph,
        cfg: ModeBConfig,
        log: Log,
    ) -> Prepared: ...

    def guards(self, spec: EndpointSpec, code: str) -> list[str]: ...

    def notes(self, spec: EndpointSpec) -> list[str]: ...
