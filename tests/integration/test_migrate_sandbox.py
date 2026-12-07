"""Needs Docker with mcr.microsoft.com/dotnet/sdk:10.0 and lma-roslyn:2, and `make up`
(Postgres). Runs the Mode A loop for real (restore, offline build, tests) without a model."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest

from lma.config import get_settings, postgres_dsn
from lma.migrate.jobs import Job, PostgresJobStore
from lma.migrate.loop import sidecar_indexer
from lma.migrate.sandbox import DotnetSandbox
from tests.unit.test_migrate_loop import EXPORT_FIX, make

pytestmark = pytest.mark.integration
SANDBOX = DotnetSandbox()


@pytest.mark.skipif(SANDBOX.available() is not None, reason="no .NET 10 SDK image")
def test_real_sandbox_deterministic_units(tmp_path: Path) -> None:
    from lma.migrate.worker import ScriptedFixWorker

    mig, _ = make(tmp_path, ScriptedFixWorker({"Shop.Export": EXPORT_FIX}), sandbox=SANDBOX)
    mig.indexer = sidecar_indexer()
    jobs = {j.name: j for j in asyncio.run(mig.run())}
    assert jobs["Shop.Core"].status in {"verified", "compiles"}
    assert jobs["Shop.Data"].status == "compiles"
    # the naive System.Text.Json port compiles but changes behaviour: the real tests catch it
    assert jobs["Shop.Export"].status in {"compiles", "failed"}
    assert jobs["Shop.Core.Tests"].status == "failed"
    assert jobs["Shop.Web"].status == "gated"


def test_postgres_job_store_roundtrip() -> None:
    store = PostgresJobStore(postgres_dsn(get_settings()))
    project = f"it-{uuid.uuid4().hex[:8]}"

    async def go() -> None:
        try:
            await store.put(Job(project, "r", "u", "U", status="compiles", data={"a": [1]}))
            j = await store.get(project, "r", "u")
            assert j is not None and j.status == "compiles" and j.data == {"a": [1]}
            j.status = "verified"
            await store.put(j)
            assert [x.status for x in await store.list(project)] == ["verified"]
        finally:
            await store.delete_project(project)

    asyncio.run(go())
