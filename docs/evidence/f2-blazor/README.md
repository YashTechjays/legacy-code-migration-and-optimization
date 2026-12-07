# F2 Blazor: a second F2 target (.NET UI stays in C#)

`lma ui-port ... --target blazor` ports an MVC 5 web project's UI to a .NET 10 Blazor Web App
with static server-side rendering (SSR). The default target stays ASP.NET Core MVC views
(`--target razor`). A project can also pick the target in its manifest:

```yaml
migration_path: {frontend: F2, ui_target: blazor}   # per project, or per repo as an override
```

The CLI flag wins over the manifest. All numbers below were measured in this worktree on
7-8 Dec 2026. Paths are relative to the repo root.

## What runs

1. Base: the same as the Razor-views target (Mode A's migration branch when it exists, else
   the B1 deterministic upgrade), in its own workspace area `workspaces/<project>/ui-blazor/`.
   The Blazor target never shares a migration branch with the Razor-views target.
2. Rule pack `lma/paths/f2_blazor` (`f2-blazor-v1`), deterministic, every rewrite recorded
   with file, legacy line and rule:
   - layout -> `Components/App.razor` (document + head) and `Components/Layout/MainLayout.razor`;
   - views and partials -> components (`LmaView<TModel>`: `Model`, `ViewData`, `ViewBag`,
     `Html`, `Url` as in a view); `Html.Partial` -> `<XView ModelArg=... />`; child actions
     -> child components that run the action (flagged for a person);
   - `Html.ActionLink` -> plain `<a href="@(Url.Action(...))">`; other Html helpers are
     rendered through ASP.NET Core's own `IHtmlHelper` (`@H(Html.X(...))`), so their HTML
     is the same as in ASP.NET Core MVC views;
   - `Html.BeginForm` (same action) -> `<EditForm FormName=... method="post">` with SSR form
     posting and the anti-forgery token; GET forms stay plain forms; cross-page posts are
     not converted (agent / person);
   - one page per GET action that renders a view, with `@page` routes from the route facts
     (`RouteConfig` defaults, `[Route]` / `[HttpGet("...")]`), cross-checked with the
     graph's Endpoint nodes when the project is ingested (a missing node is flagged, a
     route is never invented). The page runs the unchanged controller action through
     `Components/Lma/LmaMvc.cs` and renders the view it chose; a same-name POST action runs
     when the page's form is posted (model binding notes in the evidence: form fields only,
     `[Bind]` include lists applied, `ModelState` from data annotations);
   - `Program.cs` patched (or generated): `AddRazorComponents`, `UseAntiforgery`,
     `MapRazorComponents<App>`; the legacy MVC routes stay mapped behind the pages.
   - No interactive render mode. Views with scripts get a `client-script` flag for a person
     (does a part need interactivity?).
3. Checks after the rule pack and after each agent attempt:
   - rung 1: `dotnet build` in the .NET 10 Docker sandbox;
   - render check on the new side: the app in Docker (`--network none`, stand-in settings
     on a copy), every crawled page requested; a mapped page must carry the
     `blazor-enhanced-nav` header (it came from a component, not from an MVC view behind it)
     and still offer the legacy view's fields, links, buttons and token;
   - HTML structure comparison of each crawled URL with the Razor-views build of the same
     URL, same stand-in data (normalised: attribute order, whitespace, class order, token
     value and position, Blazor's `_handler` field, form `action` = page URL, dates/times).
   - Rung 6 (UI parity against the legacy app) is **NOT run**: it needs the Windows host.
     The structure comparison is against another port, not against the legacy app.
4. Fix worker (`ClaudeFixWorker`, profile `blazor`) for what has no safe rule; its context
   includes the structure differences. Guards: a component per legacy view, the legacy
   view inventory kept, no markup commented out, `@page` lines and `LmaMvc.cs` unchanged by
   the agent, no interactivity added, C# methods kept, human flags. The evidence lists the
   files the worker changed after the deterministic commit and keeps the full diff.
5. Web Forms -> Blazor: the F2 spec plus a component draft (`Components/Drafts/*.razor`:
   inputs in an `EditForm`, a form model with the validators as attributes, one submit case
   per button, TODOs with legacy lines). Never built, never merged, always `gated`.

## Results

| Run | Base | Status | Agent | Build | Render (new side) | Structure vs Razor views |
|---|---|---|---|---|---|---|
| fixture `mvc-views` (`Shop.Mvc`) | legacy cutoff + B1 upgrade | needs-review | 1 attempt, $0.30 | 0 errors | 5/5 pages, 3/3 assets | 5/5 pages identical |
| eShop MVC (`eShopLegacyMVC`) | Mode A branch `c3adaf9f7cd4` | needs-review | 1 attempt, $0.40 | 0 errors | 13/13 pages, 26/26 assets | 13/13 pages identical |
| eShop Web Forms (`eShopLegacyWebForms`) | legacy cutoff | gated | none | not built | not run | not run |

- Fixture: 4 views -> 4 components, 3 pages + 1 child component, 41 rewrites, 10 helper
  calls through `IHtmlHelper`, 7 flags (5 for a person: HtmlHelper extension, child action,
  client script). Route facts cross-checked with 4 graph Endpoint nodes (project
  `blz-mvc-views`). The worker changed 4 backend C# files only (System.Web -> ASP.NET Core,
  `[ChildActionOnly]` -> `[NonAction]`); no component was changed.
  A deterministic-only run (`--worker none`) before it: `failed` (the backend did not build
  without the port), as expected.
- eShop MVC: 7 views -> 7 components, 5 pages (Index, Details, Create, Edit, Delete; 3
  with a POST action wired), 166 rewrites, 109 helper calls through `IHtmlHelper`, 4 flags
  (2 for a person: scripts in Create / Edit). Route facts cross-checked with 15 graph
  Endpoint nodes (project `blz-eshop-legacy`). C# guard: 98 legacy methods, 121 after, none
  missing. The worker changed 2 files: the layout's `Session[...]` -> `Session.GetString`,
  and the host wiring in `Global.asax.cs` (this app's `Program.cs` calls into it, a shape
  the rule pack does not patch; it flagged `host-not-wired`). Stand-in: `UseMockData=true`
  on the run copy only.
- eShop Web Forms: 10 markup files, 99 server controls, 12 handlers -> spec + 10 component
  drafts, unbuilt, unmerged.
- Both MVC units are `needs-review`, not `compiles`: the human flags fire, by design.

## Negative controls (run)

| Target | Variant | Render check | Structure check |
|---|---|---|---|
| fixture (integration test, Razor-views reference) | unchanged | passed | 5/5 identical |
| fixture | Email field dropped from the Contact view | FAILED: `field 'Email'` missing | FAILED: `missing: ... <input ... name="Email" ...>` |
| fixture | Contact page moved to `@page "/Home/ContactUs"` | FAILED: `/Home/Contact: HTTP 500` | FAILED: HTTP 500 (Razor views: 200) |
| eShop MVC (copy of the live output) | unchanged | passed | 13/13 identical |
| eShop MVC | Name field dropped from the Create view | FAILED: `field 'Name'` missing | FAILED: 12/13, `missing: ... <input ... name="Name" ...>` |
| eShop MVC | Create page moved to `@page "/Catalog/New"` | FAILED: `/Catalog/Create: HTTP 500` | FAILED: HTTP 500 (Razor views: 200) |

A moved route falls through to the legacy MVC route, whose view no longer exists (500).
Files: `fixture-negative-controls.txt`, `eshop-negative-controls.json`. Unit tests add
function-level controls (dropped field, changed link, wrong status, URL missing on the
reference, a page that no component answered).

## Cost

Live agent spend: $0.2986 (fixture) + $0.4021 (eShop MVC) = **$0.70** of the $6 cap, local
Claude Code login (`env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN`). Web Forms and the
negative controls use no model.

## Commands

```sh
# graph route facts (own blz projects in the shared Neo4j)
uv run lma ingest workspaces/_blz-targets/mvc-views
uv run lma ingest workspaces/_blz-targets/eshop
# fixture (target from the manifest: ui_target: blazor)
env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma ui-port workspaces/_blz-targets/mvc-views \
  --project Shop.Mvc --worker claude --max-attempts 3 --unit-budget 2 \
  --reference workspaces/mvc-views/ui/shop/run/ui-shop-mvc/app
# eShop MVC (reference: the Razor-views run's app copy, the default path)
env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma ui-port workspaces/_blz-targets/eshop \
  --repo eshop-mvc --solution eShopLegacyMVC.sln --project eShopLegacyMVC --worker claude \
  --max-attempts 3 --unit-budget 3 --setting UseMockData=true
# eShop Web Forms
uv run lma ui-port workspaces/_blz-targets/eshop --repo eshop-webforms \
  --solution eShopLegacyWebForms.sln --project eShopLegacyWebForms --worker none --target blazor
# negative controls on the fixture (Docker; reference optional)
LMA_F2_BLAZOR_REFERENCE=<Razor-views app folder> uv run pytest -m "" tests/integration/test_f2_blazor_stack.py -s
```

The `_blz-targets` manifests (gitignored workspace) point at the fixture and at a copy of
the eShop clone, Mode A mirror and Razor-views run (project names `blz-mvc-views`,
`blz-eshop-legacy`). Containers: `lma-f2-blz-*` (sandbox, render, reference).

## Tests

- `make verify`: ruff, ruff format, mypy --strict clean; 442 unit tests passed, among them
  `tests/unit/test_f2_blazor.py` (20: view rules, links, forms, partials, layout, params,
  routes, page markup, fixture conversion, Web Forms draft, structure normalisation and
  negative controls, check scoring, render header, manifest option, guards) and
  `tests/unit/test_uiport_blazor.py` (4: porter flow with fakes, worker context, missing
  reference, Web Forms gated).
- `pytest -m "" tests/integration/test_f2_blazor_stack.py`: 1 passed (with the Razor-views
  reference: 5/5 identical, both negative controls fail as they should).

## Limits (not done or not verified)

- Rung 6 against the legacy app: not run (Windows host, D25). "Identical to the Razor-views
  build" means both ports render the same HTML; an error shared by both ports is not found.
- Only GET pages are crawled. POST flows (validation messages on an invalid post, 302 on a
  valid one) were checked by hand on the fixture during development, not by the gate.
- Static SSR only. Scripts are kept as static tags and flagged; no interactivity was added.
- MVC filters do not run through the bridge: `[Authorize]` is copied as `@attribute`, other
  action filters are flagged for a person. POST binding reads form fields only (MVC also
  read route and query values); conversion errors are not added to `ModelState`.
- Hosts whose `Program.cs` calls into `Global.asax.cs` (eShop) are not patched by the rule
  pack: flagged, wired by the agent.
- The graph cross-check matches by path, not by verb (a GET page is matched by
  `POST /Catalog/Create` when that is the only node).
- Editor / display templates stay MVC views (flagged). Web Forms drafts are never built.
- No Razor-views reference -> the structure check does not run and the unit is
  `needs-review`.
- The fixture integration test stands in for Mode A with a small hand port of the backend.
