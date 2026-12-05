"""The LangGraph migration workflow (gate interrupt, checkpoints) and memory/playbook."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from lma.agents.workflow.migrate_graph import build_migrate_workflow, run_migrate_workflow
from lma.memory.playbook import Memory, playbook_for, trigger_key
from lma.migrate.loop import api_changes
from lma.migrate.worker import ScriptedFixWorker
from tests.unit.test_migrate_loop import EXPORT_FIX, by_name, make


def _run(mig: Any, decide: Any, interactive: bool = True) -> dict[str, Any]:
    app = build_migrate_workflow(mig, InMemorySaver())
    return asyncio.run(
        run_migrate_workflow(mig, app, thread_id="t1", interactive=interactive, decide=decide)
    )


def test_workflow_asks_at_the_gate_and_records_the_answer(tmp_path: Path) -> None:
    mig, store = make(tmp_path, ScriptedFixWorker({"Shop.Export": EXPORT_FIX}))
    asked: list[dict[str, Any]] = []

    def decide(payload: dict[str, Any]) -> str | bool:
        asked.append(payload)
        return "yash"

    state = _run(mig, decide)
    assert [p["unit"] for p in asked] == ["Shop.Web"]
    assert asked[0]["reasons"] == ["webforms"]
    jobs = by_name(asyncio.run(store.list(mig.project)))
    assert jobs["Shop.Web"].approved_by == "yash"
    assert jobs["Shop.Core.Tests"].status == "verified"
    assert state["statuses"]["Shop.Export/Shop.Export.csproj"] == "compiles"  # credited later
    assert jobs["Shop.Export"].status == "verified"


def test_workflow_rejected_gate_stays_gated(tmp_path: Path) -> None:
    mig, store = make(tmp_path, ScriptedFixWorker({"Shop.Export": EXPORT_FIX}))
    _run(mig, lambda _p: False)
    assert by_name(asyncio.run(store.list(mig.project)))["Shop.Web"].status == "gated"


def test_workflow_non_interactive_never_interrupts(tmp_path: Path) -> None:
    mig, store = make(tmp_path, None, only={"Shop.Core", "Shop.Web"})

    def boom(_p: dict[str, Any]) -> bool:
        raise AssertionError("must not ask")

    _run(mig, boom, interactive=False)
    assert by_name(asyncio.run(store.list(mig.project)))["Shop.Web"].status == "gated"


DIFF = """
-using System.Web.Script.Serialization;
+using System.Text.Json;
+using System.Web;
 using Shop.Core;
-using System.Linq;
+using System.Linq;
+    <PackageReference Include="System.Text.Json" Version="9.0.0" />
"""


def test_api_changes_are_code_free() -> None:
    a = api_changes(DIFF)
    assert a == {
        "usings_added": ["System.Text.Json", "System.Web"],
        "usings_removed": ["System.Web.Script.Serialization"],
        "packages_added": ["System.Text.Json 9.0.0"],
        "packages_removed": [],
    }


def test_trigger_keys() -> None:
    assert trigger_key("System.Web.Extensions: JavaScriptSerializer ...") == "System.Web.Extensions"
    assert trigger_key("package Foo 1.2: no .NET Standard build") == "package Foo"


def _evidence(d: Path, name: str, status: str, attempts: int, commit: str) -> None:
    d.mkdir(parents=True, exist_ok=True)
    ev = {
        "kind": "unit-evidence",
        "status": status,
        "commit": commit,
        "unit": {"name": name, "path": f"{name}/{name}.csproj"},
        "deterministic": {"missing": ["System.Web.Extensions: JavaScriptSerializer"]},
        "agent_api_changes": api_changes(DIFF),
        "attempts": [{"n": 1, "summary": "Ported to System.Text.Json; Password=hunter2"}]
        * attempts,
    }
    (d / f"{name.lower()}.json").write_text(json.dumps(ev))


def test_memory_learns_only_verified_agent_fixes_and_stays_isolated(tmp_path: Path) -> None:
    ev = tmp_path / "ev"
    _evidence(ev, "Acme.Export", "verified", 1, "a" * 40)
    _evidence(ev, "Acme.Core", "verified", 0, "b" * 40)  # no agent: nothing to learn
    _evidence(ev, "Acme.Web", "needs-review", 2, "c" * 40)  # not verified: never learned
    mem = Memory(tmp_path / "ws", "client-a")
    assert mem.record_outcomes(ev) == {"learned": 1, "promoted": 1}
    assert mem.record_outcomes(ev) == {"learned": 0, "promoted": 0}  # idempotent
    pm = mem.project_memory()
    (fix,) = pm["fixes"].values()
    assert fix["unit"] == "Acme.Export" and "hunter2" not in fix["summary"]
    pb_text = (tmp_path / "ws" / "_playbook" / "playbook.json").read_text()
    assert "Acme" not in pb_text and "client-a" not in pb_text and "hunter2" not in pb_text
    assert "System.Text.Json" in pb_text
    # another project gets the playbook lesson, not client-a's project memory
    other = playbook_for(tmp_path / "ws", "client-b")
    lessons = other(None, ["System.Web.Extensions: JavaScriptSerializer"], [])
    assert len(lessons) == 1 and lessons[0].startswith("Playbook (System.Web.Extensions)")
    assert "Acme" not in lessons[0]
    own = playbook_for(tmp_path / "ws", "client-a")(None, ["System.Web.Extensions: x"], [])
    assert any("In this project, Acme.Export" in x for x in own)
    assert other(None, [], []) == []
    mem.record_decision("approve-gated-unit", "Acme.Web", "yash")
    assert mem.project_memory()["decisions"][0]["by"] == "yash"
