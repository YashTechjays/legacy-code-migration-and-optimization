"""Needs Docker with mariadb:11.4, lma-php:5.6, lma-python:3.12 and lma-ui:1 (`make
ui-sidecar`). Records the demo checkout page in Chromium on PHP 5.6, then proves UI parity
passes a faithful React port and fails a broken one (no model: scripted workers)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from lma.envresolver.resolve import image_present
from lma.frontend.run import F1Config, run_frontend
from lma.ingest.manifest import load_manifest
from lma.migrate.worker import ScriptedFixWorker

pytestmark = pytest.mark.integration
ROOT = Path(__file__).parents[2]
NEEDED = ("mariadb:11.4", "lma-php:5.6", "lma-python:3.12", "lma-ui:1")

PAGE = """export default function Checkout() {
  return (
    <>
      <h1>Checkout</h1>
      <form method="post" action="/checkout.php">
        <input name="total" />
        <button>Place order</button>
      </form>
    </>
  );
}
"""
# broken on purpose: the field is renamed, so the browser submits `amount`, not `total`
BROKEN = PAGE.replace('name="total"', 'name="amount"')
INDEX = """import type { ComponentType } from "react";
import Checkout from "./Checkout";

export const pages: Record<string, ComponentType> = { "/checkout.php": Checkout };
"""
# legacy page is quirks mode (no doctype); the port matches it
HTML = """<html><head><meta charset="utf-8" /><title></title></head>
<body><div id="root"></div><script type="module" src="/src/main.tsx"></script></body></html>
"""


def _worker(page: str) -> ScriptedFixWorker:
    edits = [
        ("write_file", {"path": "src/pages/Checkout.tsx", "content": page}),
        ("write_file", {"path": "src/pages/index.ts", "content": INDEX}),
        ("write_file", {"path": "index.html", "content": HTML}),
    ]
    return ScriptedFixWorker({"/checkout.php": edits})


def _run(tmp_path: Path, page: str, name: str) -> dict[str, Any]:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml")
    m.workspace_root = tmp_path / "ws"
    cfg = F1Config(max_attempts=1, output=tmp_path / name)
    return asyncio.run(
        run_frontend(m, "shop-web", worker=_worker(page), cfg=cfg, log=lambda *_: None)
    )


@pytest.mark.skipif(not all(image_present(i) for i in NEEDED), reason="images missing")
def test_faithful_port_is_verified_and_a_broken_one_fails(tmp_path: Path) -> None:
    ok = _run(tmp_path, PAGE, "good")["pages"][0]
    assert ok["status"] == "verified", ok["detail"]
    par = ok["parity"]
    assert par["passed"] == par["total"] >= 3
    assert any(c["hidden"] for c in par["cases"])

    bad = _run(tmp_path, BROKEN, "bad")["pages"][0]
    assert bad["status"] == "failed"
    failed = {c["id"]: c for c in bad["parity"]["cases"] if not c["ok"]}
    assert "form0-fill-submit" in failed and not failed["form0-fill-submit"]["checks"]["forms"]
    assert any("amount" in p for p in failed["form0-fill-submit"]["problems"])
