"""Per-endpoint YARP routes for .NET web units (lma/delivery/yarp.py)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from lma.delivery.yarp import (
    LEGACY,
    MIGRATED,
    OPTIONAL,
    build_routes,
    instantiate,
    overlaps,
    parse_registrations,
    render_routes_md,
    render_yarp_config,
    to_core,
)
from lma.delivery.yarp_check import make_probes, sample_path
from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest

FIX = Path(__file__).parents[1] / "fixtures" / "dotnet"

ROUTE_CONFIG = r"""
public class RouteConfig {
    public static void RegisterRoutes(RouteCollection routes) {
        routes.IgnoreRoute("{resource}.axd/{*pathInfo}");
        // routes.MapRoute("Old", "old/{x}");   commented out: not a registration
        routes.MapRoute(
            name: "Product",
            url: "p/{id}",
            defaults: new { controller = "Catalog", action = "Details" },
            constraints: new { id = @"\d+" }
        );
        routes.MapRoute("Default", "{controller}/{action}/{id}",
            new { controller = "Home", action = "Index", id = UrlParameter.Optional });
        routes.MapPageRoute("EditRoute", "Catalog/Edit/{id}", "~/Catalog/Edit.aspx");
        routes.MapRoute(name: RouteNames.Dynamic, url: SomeHelper.Url());
        modelBuilder.Entity<Item>().Ignore(ci => ci.PictureUri);
    }
}
public class WebApiConfig {
    public static void Register(HttpConfiguration config) {
        config.Routes.MapHttpRoute(
            name: "DefaultApi", routeTemplate: "api/{controller}/{id}",
            defaults: new { id = RouteParameter.Optional });
    }
}
"""

AREA = """
public class AdminAreaRegistration : AreaRegistration {
    public override string AreaName { get { return "Admin"; } }
    public override void RegisterArea(AreaRegistrationContext context) {
        context.MapRoute("Admin_default", "Admin/{controller}/{action}/{id}",
            new { action = "Index", id = UrlParameter.Optional });
    }
}
"""


def test_parse_registrations_literals_only() -> None:
    regs = parse_registrations("App_Start/RouteConfig.cs", ROUTE_CONFIG)
    kinds = [(r.kind, r.name) for r in regs]
    assert kinds == [
        ("ignore", ""),
        ("mvc", "Product"),
        ("mvc", "Default"),
        ("page", "EditRoute"),
        ("mvc", ""),
        ("api", "DefaultApi"),
    ]
    prod = regs[1]
    assert prod.template == "p/{id}" and prod.defaults == {
        "controller": "Catalog",
        "action": "Details",
    }
    assert prod.constraints == {"id": r"\d+"} and prod.line == 6
    assert regs[2].defaults["id"] == OPTIONAL
    assert regs[3].page == "~/Catalog/Edit.aspx"
    assert regs[4].template is None and regs[4].problems  # non-literal: reported, not guessed
    area = parse_registrations("Areas/Admin/AdminAreaRegistration.cs", AREA)
    assert area[0].area == "Admin" and area[0].template == "Admin/{controller}/{action}/{id}"


def test_instantiate_conventional_routes() -> None:
    t, d = "{controller}/{action}/{id}", {"controller": "Home", "action": "Index", "id": OPTIONAL}
    assert instantiate(t, d, {}, {"controller": "Home", "action": "Index"}) == [
        "/",
        "/Home",
        "/Home/Index/{id?}",
    ]
    assert instantiate(t, d, {}, {"controller": "Catalog", "action": "Edit"}) == [
        "/Catalog/Edit/{id?}"
    ]
    # a route without {controller} reaches only its default controller / action
    pd = {"controller": "Catalog", "action": "Details"}
    assert instantiate("p/{id}", pd, {}, {"controller": "Catalog", "action": "Details"}) == [
        "/p/{id}"
    ]
    assert instantiate("p/{id}", pd, {}, {"controller": "Catalog", "action": "Edit"}) is None
    # constraint on controller filters, area route needs the area default... via values
    assert (
        instantiate(
            "{controller}/x", {}, {"controller": "^(Home|About)$"}, {"controller": "Catalog"}
        )
        is None
    )
    # an optional parameter followed by a required segment is not optional
    assert instantiate("{a}/{b}/end", {"a": "x"}, {}, {}) == ["/{a}/{b}/end"]
    # Web API: no {action} in the template
    assert instantiate("api/{controller}/{id}", {"id": OPTIONAL}, {}, {"controller": "Orders"}) == [
        "/api/Orders/{id?}"
    ]


def test_attribute_templates_to_core() -> None:
    assert to_core("~/items/{id:int}/pic")[0] == "/items/{id:int}/pic"
    assert to_core("api/{*rest}")[0] == "/api/{*rest}"
    assert to_core("x/{id:int?}")[0] == "/x/{id:int?}"
    path, notes = to_core("x/{code:mycustom}")
    assert path == "/x/{code}" and "mycustom" in notes[0]


def test_overlaps() -> None:
    assert overlaps("/Catalog/{id}", "/Catalog/Index/{id?}")
    assert overlaps("/api/Brands", "/api/Brands/{id?}")
    assert not overlaps("/api/Brands", "/api/Files/{id?}")
    assert overlaps("/X.svc/{**rest}", "/X.svc/Get")
    assert not overlaps("/a/b", "/a/b/c")


def _sidecar(name: str) -> Any:
    data = json.loads((FIX / name).read_text())
    return lambda root: data


@pytest.fixture(scope="module")
def orders() -> dict[str, Any]:
    m = load_manifest(FIX / "manifest.yaml")
    g, _ = build_project(m, dotnet_runner=_sidecar("legacy-orders.sidecar.json"))
    root = m.repo_root(next(r for r in m.repos if r.name == "legacy-orders"))
    # its .csproj lists no references, so it is not detected as a web project: name the app
    return build_routes(g, "legacy-orders", root, {}, apps=["LegacyOrders"])


def test_legacy_orders_routes(orders: dict[str, Any]) -> None:
    rs = {(r["path"], tuple(r["methods"])): r for r in orders["routes"]}
    # Web API 2 attribute routes keep their constraints and verbs
    assert ("/api/orders/{id:int}", ("GET",)) in rs
    assert ("/api/orders", ("POST",)) in rs
    # MVC conventional with no route table: the template default is assumed and flagged
    rep = [r for r in orders["routes"] if r["kind"] == "mvc"]
    assert rep and all(any("not found" in f for f in r["flags"]) for r in rep)
    assert any("assumed the MVC template default" in n for n in orders["notes"])
    # WCF: the service file and its sub-paths, all operations together
    assert any(p.endswith(".svc") for p, _ in rs) and any(
        p.endswith(".svc/{**rest}") for p, _ in rs
    )
    assert all(r["cluster"] == LEGACY for r in orders["routes"])  # nothing verified
    # the WinForms "MainController" is not a web endpoint
    assert not any("Main" in h for r in orders["routes"] for h in r["handlers"])


@pytest.fixture(scope="module")
def solution() -> tuple[Any, Path]:
    m = load_manifest(FIX / "legacy-solution.manifest.yaml")
    g, _ = build_project(m, dotnet_runner=_sidecar("legacy-solution.sidecar.json"))
    return g, m.repo_root(m.repos[0])


def test_legacy_solution_page_and_wcf_follow_unit_status(solution: tuple[Any, Path]) -> None:
    g, root = solution
    res = build_routes(
        g,
        "shop",
        root,
        {"Shop.Services/Shop.Services.csproj": "verified", "Shop.Web/Shop.Web.csproj": "compiles"},
    )
    by = {r["path"]: r for r in res["routes"]}
    assert by["/Checkout.aspx"]["cluster"] == LEGACY
    assert by["/Checkout.aspx"]["status"] == "compiles"
    assert by["/OrderService.svc"]["cluster"] == MIGRATED
    assert by["/OrderService.svc/{**rest}"]["cluster"] == MIGRATED
    doc = json.loads(render_yarp_config(res))["ReverseProxy"]
    clusters = {v["Match"]["Path"]: v["ClusterId"] for v in doc["Routes"].values()}
    assert clusters["/OrderService.svc"] == MIGRATED and clusters["/{**catch-all}"] == LEGACY
    assert "flagged for a person" in render_routes_md(res)


def test_conflicts_and_previews(solution: tuple[Any, Path]) -> None:
    g, root = solution
    # moving one route is a preview, labelled; the rest stays where the evidence says
    res = build_routes(g, "shop", root, {}, move=["/Checkout.aspx"])
    by = {r["path"]: r for r in res["routes"]}
    assert by["/Checkout.aspx"]["cluster"] == MIGRATED
    assert by["/Checkout.aspx"]["status"].startswith("moved to migrated (preview")
    assert by["/OrderService.svc"]["cluster"] == LEGACY
    res = build_routes(g, "shop", root, {}, assume_migrated=["Shop.Web"])
    assert {r["path"]: r["cluster"] for r in res["routes"]}["/Checkout.aspx"] == MIGRATED


def test_probes_for_the_yarp_check() -> None:
    routes = [
        {"path": "/api/b/{id:int?}", "methods": ["GET"], "cluster": MIGRATED},
        {"path": "/api/b/{id:int?}", "methods": ["DELETE"], "cluster": LEGACY},
        {"path": "/c/{x:regex(^a$)}", "methods": [], "cluster": LEGACY},
    ]
    assert sample_path("/api/b/{id:int?}") == "/api/b/7"
    assert sample_path("/c/{x:regex(^a$)}") is None
    probes = {p["id"]: p for p in make_probes(routes)}
    assert probes["r0"]["expect"] == MIGRATED and not probes["r0"]["assert"]  # overlap
    assert probes["r0-wrong-method"]["method"] == "POST"
    assert "r2" not in probes and probes["unknown"]["expect"] == LEGACY
