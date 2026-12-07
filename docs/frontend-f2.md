# F2: .NET UI -> ASP.NET Core Razor on .NET 10 (`lma ui-port`)

Built on 7 Dec 2026. F2 is the frontend path for clients who want to stay in C#. Every
number below was measured in this repo on 7 Dec 2026. Evidence is in `docs/evidence/f2/`.

## What it does

`lma ui-port <target> --solution S --project P [--repo R] [--worker claude|none]` runs on
one web project. Code: `lma/uiport/`. Rule pack: `lma/paths/f2_razor/`. CLI module:
`lma/cli_ui.py`, registered in `lma/cli.py` with one line.

**MVC 5 (Razor views)**

1. **UI workspace.** The tool clones Mode A's mirror and starts from its `lma/migration`
   branch, so the backend is already on .NET 10. If there is no Mode A mirror, it uses the
   same mirror recipe from the legacy cutoff:
   - if the web project itself is still old-style, the B1 deterministic upgrade runs first;
   - if a dependency is still old-style, the unit is `blocked` (run `lma migrate` first).

   The workspace is `workspaces/<project>/ui/<repo>`. The client's checkout and Mode A's
   mirror are only read.
2. **Views reset to the legacy cutoff**, then the deterministic rule pack
   (`f2_razor/rules.yaml`, version `f2-razor-v1`) runs. Every rewrite is recorded with its
   file and legacy line. What the pack does:
   - **Helpers to tag helpers** where the output is the same: `LabelFor`, `TextBoxFor`,
     `HiddenFor`, `PasswordFor`, `ValidationMessageFor` (without a custom message),
     `ValidationSummary`, `ActionLink` (all four MVC 5 overloads), `Partial` /
     `RenderPartial` -> `<partial>`.
   - **Kept unchanged**, because the same helper exists on `IHtmlHelper` with the same
     output: `BeginForm`, `AntiForgeryToken`, `EditorFor`, `DisplayFor`, `DropDownList*`,
     `TextAreaFor`, `CheckBoxFor`, `Raw`, and others listed in `keep`.
   - **Bundles**: `BundleConfig.cs` is parsed from the legacy tree. `Scripts.Render` and
     `Styles.Render` become static `<script>` / `<link>` tags. `{version}` and `*` are
     resolved against the files on disk, and the non-minified file is preferred, as
     System.Web.Optimization does in debug.
   - **Small replacements**: `Request.IsAuthenticated`, `Request.QueryString`,
     `HttpContext.Current`, `Request.RawUrl`, `IHtmlString` / `MvcHtmlString`.
   - **`@using System.Web.*`** lines are removed.
   - **`_ViewImports.cshtml`** is generated per Views folder: namespaces from
     `Views/web.config`, the tag helpers, and `Microsoft.AspNetCore.Html` when the views
     use it. The tool also adds the csproj `<Content>` items when the project lists its
     files explicitly.
   - **Flags.** For a person: child actions (`Html.Action`, `[ChildActionOnly]`, which
     become view components), HtmlHelper extensions and their calls, Ajax helpers,
     WebGrid. For the agent: session in views, `ViewContext.Controller`, `Request.Url`,
     `@helper`, `EnumDropDownListFor`.

   Each converted view is checked against its legacy inventory before anything builds.
3. **Build in the .NET 10 sandbox** (rung 1). The sandbox is `lma/migrate/sandbox.py`:
   restore with network, build with `--network none`.
4. **Render check on the new side** (`lma/uiport/render.py`). This is not parity. The
   steps:
   - The built app runs in `mcr.microsoft.com/dotnet/sdk:10.0`, with `--network none` and a
     unique container name that is removed afterwards. It listens on 127.0.0.1 inside the
     container.
   - Stand-in settings (for example `UseMockData=true`) are written to the run copy only.
   - Pages to request come from the controllers: GET actions with no required parameters,
     then links found on rendered pages (at most 2 URLs per route shape and 40 pages).
   - Each page must return 200, and every form field, validation message, link text,
     submit button and antiforgery token in the legacy view's inventory must be there. The
     inventory includes the view's partials and its layout.
   - Every script, style and image referenced must be served.
   - A link whose query string carries `class=` or `style=` fails the check. This is the
     MVC 5 `ActionLink` overload that binds differently on ASP.NET Core (see the finding
     below).

   curl inside the container was enough, so no browser image was needed.
5. **Agent fixes the rest** (only if the build or the render check fails). The agent is
   `ClaudeFixWorker` with a `razor` profile (`lma/uiport/prompts.py`). It gets the same
   tools as Mode A, scoped to the project, plus `render`. Legacy text goes through
   `lma.gateway.injection.annotate` and redaction. After each attempt, our own build and
   render check run again. The loop is capped by attempts and budget, and stops when an
   attempt makes no progress.
6. **Guards, then status.** The guards fire when:
   - a view lost a field, link or form from its legacy inventory;
   - a view was deleted;
   - markup was commented out;
   - C# methods disappeared (Mode A's guard against the UI base);
   - a human flag was raised;
   - the render check failed;
   - legacy text was addressed to an AI.

   The ladder: rung 1 is recorded. Rung 2 is not run (the covering test projects run in
   Mode A). Rung 6 is "not run: legacy .NET Framework UI needs the Windows host". Status
   uses `status_for(required=(1, 2, 6))`, so the best possible status is `compiles` or
   `needs-review`, never `verified`. A finished unit is merged into the UI mirror's
   `lma/migration` branch.
7. **Evidence** per project via `lma/verification` (ladder plus evidence JSON and
   Markdown), with extra sections for the render check and the rule pack. A run report is
   written to `runs/ui-port-*.{json,md}`.

**Web Forms (.aspx / .ascx / .master)**

These produce a spec and a Razor Pages draft only, and the unit is always `gated` for a
person.
- **The spec** lists, each with its line: server controls (by category), events wired to
  handlers, code-behind handlers with their line ranges, data bindings, and code markers
  (ViewState, IsPostBack, Session, Response.Redirect / Write, FindControl, page lifecycle).
- **The draft:**
  - each page becomes `Pages/<name>.cshtml` plus a PageModel;
  - inputs get `[BindProperty]`, with validator attributes taken from the validator
    controls;
  - each button becomes an `OnPost<Handler>` with a TODO naming the legacy handler and its
    lines;
  - data controls (GridView, ListView, ...) are kept verbatim inside a Razor comment for
    the person.

The drafts sit on the unit branch. They are not built and not merged.

## Live runs (7 Dec 2026)

| Target | Project | Result | Agent | Cost |
|---|---|---|---|---:|
| real-targets/eshop-legacy (eshop-mvc, on Mode A's branch c3adaf9f7cd4) | eShopLegacyMVC | `compiles` | 1 attempt, 8 turns, 31.7 s | $0.076 |
| real-targets/eshop-legacy (eshop-webforms, legacy cutoff) | eShopLegacyWebForms | `gated` | none | $0.00 |
| tests/fixtures/dotnet/legacy-solution | Shop.Web (Web Forms) | `gated` | none | $0.00 |
| tests/fixtures/dotnet/mvc-views (legacy cutoff, B1 upgrade first) | Shop.Mvc | `needs-review` | 1 attempt, 28 turns, 88.8 s | $0.309 |

**eShopLegacyMVC** (`docs/evidence/f2/eshop-mvc-*.md|json`)
- **Rule pack.** 9 views, 61 rewrites, 74 helper calls kept, 0 not converted. 1 flag, for
  the agent: the session indexer in `_Layout.cshtml`. 0 flags for a person. All 5 bundles
  resolved to static files.
- **First build: 2 errors**, both from the session indexer. The agent changed one line in
  `_Layout.cshtml` (`Context.Session.GetString(...)`). The build then passed with 0 errors
  and 9 warnings.
- **Render check: passed.**
  - The app started with `UseMockData=true` (eShop's own mock catalog) as the stand-in data
    layer.
  - 13 pages returned 200: `/`, `/Catalog`, `/Catalog/Create`, and Edit / Details /
    Delete for ids 1 and 2, plus paging links.
  - No field, link or form from the legacy inventory was missing.
  - 26 of 26 assets were served.
  - The check took 7.8 s.
- **Guards:** none fired. 8 files changed. Merged into the UI mirror.
- **An earlier identical run** (before the evidence fix for the changed-files list) also
  ended `compiles`, in 1 attempt, for $0.087.

**eShopLegacyWebForms** (`docs/evidence/f2/eshop-webforms-*.md`): 10 markup files, 99
server controls, 12 handlers. The spec and drafts are on `lma/unit/ui-eshoplegacywebforms`.

**legacy-solution Shop.Web** (`docs/evidence/f2/legacy-solution-webforms-evidence.md`):
`Checkout.aspx`, with 4 server controls and 1 handler (`Page_Load`,
`Checkout.aspx.cs:13-21`, with `Response.Write` at line 20). The Pay button has no server
event, and the draft says so.

**mvc-views fixture Shop.Mvc** (`docs/evidence/f2/mvc-views-fixture-*.md`; a synthetic MVC 5
project with a child action, an HtmlHelper extension, bundles and a form): no Mode A
branch, so the B1 deterministic upgrade ran first. Rule pack: 6 views, 18 rewrites, 4
helper calls kept, 1 left as is (`ValidationMessageFor` with a custom message), 6 flags,
4 for a person. First build: 23 errors. The agent wrote `Program.cs`, turned the `Menu`
child action into a `MenuViewComponent`, ported the `Badge` extension to `IHtmlHelper`
(11 files changed); the build then passed (0 errors, 0 warnings) and the render check
passed (5 pages, 200, nothing missing, 3/3 assets, 2.6 s). Status `needs-review`, as
designed: the 4 human flags fired, and the C# guard fired because
`HomeController::Menu` no longer exists (it moved to the view component; a person
confirms the output is the same).

The runs used prompt `f2-razor-v1`. After the fixture run the agent's summary said the
prompt had told it the backend was already on .NET 10, which was not true for a project with
no Mode A branch; prompt `f2-razor-v2` now tells it where the backend stands (the base note
is passed on). v2 has not been run live. The full agent summaries are in the evidence JSON
(`attempts[].summary`); the Markdown shows the start only.

**Total live model spend: $0.47** (3 agent runs: $0.087 + $0.076 + $0.309; budget $8).

## Finding: Mode A's eShop views lose CSS classes on links

The render check was run against Mode A's own eShop build (`lma migrate` output, with the
MVC 5 views kept as they were): `docs/evidence/f2/mode-a-eshop-render-check.txt`.
- **All 16 crawled pages return 200**, but their links carry `?class=...`. For example,
  "Create New" renders as `href="/Catalog/Create?class=btn%20esh-button%20esh-button-primary"`.
- **Cause.** `Html.ActionLink("Create New", "Create", null, new { @class = ... })` means
  `(text, action, routeValues, htmlAttributes)` in MVC 5. On ASP.NET Core the same call
  binds to `(text, action, controller, routeValues)`, so the CSS class becomes a query
  string value and the link loses its styling.
- **Scope.** Three distinct links are affected: Create New, Back to List
  (`esh-button-secondary`) and `esh-link-item`. The build passes, and the inventory (link
  text) still matches, which is why the `attr-in-url` check was added.
- **F2 avoids it.** F2's `ActionLink` conversion keeps the class
  (`<a asp-action="Create" class="btn esh-button esh-button-primary">`), and the F2 run
  shows no `attr-in-url` failure.
- **Mode A itself was not changed.** Running `lma ui-port` after `lma migrate` fixes the
  views.

## Limits (honest)

- **Render check is not parity.**
  - It proves that pages render and still offer the legacy fields, links, forms and
    buttons.
  - It does not compare layout, CSS classes (apart from the `attr-in-url` case), text,
    validation behaviour, or POST results.
  - Rung 6 stays not run until the Windows host exists (D25: account still open).
- **Views are reset to the legacy cutoff** before conversion. Any view edits on Mode A's
  branch are replaced; the evidence lists them under "views reset".
- **The UI mirror is a clone of Mode A's mirror at one point in time.** A later
  `lma migrate` does not flow in on its own: rerun `ui-port` on a fresh UI workspace.
- **Route mapping is heuristic.**
  - It uses regex over controllers plus RouteConfig defaults.
  - Attribute routes, areas and custom route constraints are not read.
  - Pages that need parameters are reached only through links on other pages, or with
    `--page`.
- **The stand-in data layer is whatever the app offers** (`--setting KEY=VALUE` on the run
  copy). Without one, pages that need a database fail the render check. That shows as a
  render failure, not as a pass.
- **Web Forms drafts are not built**, and their quality was not measured. They are a
  starting point for a person.
- **Blazor is not built.** Razor Pages is used only for the Web Forms drafts. MVC views
  stay MVC views.
- **Some cases are flagged, not converted:** child actions, HtmlHelper extensions, Ajax
  helpers, WebGrid and `@helper`. On eShop none of these occurred.
