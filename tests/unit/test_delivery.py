"""Delivery without Docker: route table + renderings, PR bundles and the series check."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from lma.delivery.bundles import check_series, modea_bundles, modeb_bundles
from lma.delivery.routes import LEGACY, NEW, Route, render_nginx, render_yarp, route_table
from lma.migrate.workspace import git
from tests.unit.test_catchup import _setup


def _routes() -> list[Route]:
    return [
        Route("/api/invoice", "^api/invoice/?$", "api/invoice.php", "verified", NEW),
        Route("/checkout.php", "^checkout\\.php$", "checkout.php", "gated", LEGACY),
    ]


def test_route_table_sends_only_verified_endpoints_to_the_new_app(tmp_path: Path) -> None:
    ev = tmp_path / "ev"
    ev.mkdir()
    (ev / "a.json").write_text(json.dumps({"status": "verified"}))
    (ev / "b.json").write_text(json.dumps({"status": "failed"}))
    eps = [("/a", "a.php", "^a$"), ("/b", "b.php", "^b$"), ("/c", "c.php", "^c$")]
    rows = route_table(eps, ev, lambda r: r.strip("/"))
    assert [(r.route, r.status, r.upstream) for r in rows] == [
        ("/a", "verified", NEW),
        ("/b", "failed", LEGACY),
        ("/c", "not migrated", LEGACY),
    ]


def test_nginx_and_yarp_renderings() -> None:
    conf = render_nginx(_routes())
    assert "location ~ ^/api/invoice/?$" in conf
    assert "checkout" not in conf.split("location /")[0].split("server {")[1]
    assert conf.rstrip().endswith("}") and conf.count("{") == conf.count("}")
    yarp = json.loads(render_yarp(_routes()))["ReverseProxy"]
    assert yarp["Routes"]["migrated-0"]["Match"]["Path"] == "/api/invoice/{**rest}"
    assert yarp["Routes"]["legacy-fallback"]["ClusterId"] == "legacy"
    assert len(yarp["Routes"]) == 2


def test_modea_bundles_follow_unit_order_and_reproduce_the_branch(tmp_path: Path) -> None:
    mig, _ = _setup(tmp_path)
    jobs = asyncio.run(mig.store.list(mig.project))
    rep = modea_bundles(mig.ws, tmp_path / "out", jobs)
    names = [(b["unit"], b["status"], b["draft"]) for b in rep["bundles"]]
    assert names[0][0] == "Shop.Core" and ("Shop.Data", "compiles", True) in names
    assert all(not d for u, s, d in names if s == "verified")
    assert any(x["unit"] == "Shop.Web" and x["status"] == "gated" for x in rep["not_delivered"])
    sc = rep["series_check"]
    assert sc["ok"] and sc["reproduces"] and sc["revert_ok"]
    pr = (Path(rep["bundles"][0]["dir"]) / "PR.md").read_text()
    assert "Rollback" in pr and "Verification ladder" in pr
    draft = next(b for b in rep["bundles"] if b["unit"] == "Shop.Data")
    assert (Path(draft["dir"]) / "PR.md").read_text().startswith("# DRAFT:")


def test_series_check_reports_a_patch_that_does_not_apply(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    git(["init", "-q", "-b", "main"], repo)
    git(["config", "user.email", "t@t"], repo)
    git(["config", "user.name", "t"], repo)
    (repo / "a.txt").write_text("one\n")
    git(["add", "-A"], repo)
    git(["commit", "-qm", "base"], repo)
    base = git(["rev-parse", "HEAD"], repo).strip()
    (repo / "a.txt").write_text("two\n")
    git(["commit", "-qam", "target"], repo)
    good = tmp_path / "good.patch"
    good.write_text(git(["diff", base, "HEAD"], repo))
    bad = tmp_path / "bad.patch"
    bad.write_text(good.read_text().replace("-one", "-zero"))
    assert check_series(repo, base, "HEAD", [("good", good)], ["a.txt"])["ok"]
    res = check_series(repo, base, "HEAD", [("bad", bad)], ["a.txt"])
    assert not res["ok"] and res["applies"] == [{"bundle": "bad", "ok": False}]


def test_modeb_bundles_skip_unverified_route_modules(tmp_path: Path) -> None:
    from lma.ingest.manifest import load_manifest
    from lma.modeb.run import output_repo

    root = Path(__file__).parents[2]
    m = load_manifest(root / "demo-targets/manifest.yaml", tmp_path)
    app = output_repo(m, "billing-api")
    (app / "app/routes/invoice.py").write_text('router = None  # "/api/invoice"\n')
    (app / "app/routes/checkout.py").write_text('router = None  # "/checkout.php"\n')
    (app / "app/php.py").write_text("def intval(x): return 0\n")
    git(["add", "-A"], app)
    git(["commit", "-qm", "ports"], app)
    rep = modeb_bundles(app, _routes(), tmp_path / "out")
    files = {b["slug"]: b["files"] for b in rep["bundles"]}
    assert "app/php.py" in files["service"] and "app/routes/checkout.py" not in files["service"]
    assert files["api-invoice"] == ["app/routes/invoice.py"]
    assert [x["unit"] for x in rep["not_delivered"]] == ["/checkout.php"]
    assert rep["series_check"]["ok"]
