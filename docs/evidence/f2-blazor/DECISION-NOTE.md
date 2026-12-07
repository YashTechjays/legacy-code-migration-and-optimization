# Proposed decision D28 (for DECISIONS.md, not applied)

## D28 (8 Dec 2026): Blazor as the second F2 target

- F2 has two targets, chosen per project or per repo: `migration_path.ui_target: razor`
  (ASP.NET Core MVC views, default) or `blazor`; `lma ui-port --target` overrides.
- Blazor = .NET 10 Blazor Web App, static SSR only. Interactivity is never added by the
  agent: views with scripts are flagged for a person.
- Pages run the unchanged controller actions through a generated bridge
  (`Components/Lma/LmaMvc.cs`); Html helpers render through ASP.NET Core's `IHtmlHelper`, so
  the HTML matches the Razor-views port. `@page` routes come from the route facts and are
  cross-checked with the graph's Endpoint nodes; the agent may not change them.
- Gates: rung 1 build; render check on the new side (a page must come from a component);
  HTML structure comparison with the Razor-views build of the same URL and stand-in data.
  Rung 6 against the legacy app stays not run until the Windows host exists.
- The Blazor target needs a Razor-views run of the same project as its reference; without
  one the structure check does not run and the unit is needs-review.
- Web Forms -> Blazor: spec + component draft only, always gated (as for Razor Pages).
- Measured: fixture and eShop MVC both build, render and match the Razor-views build
  (5/5 and 13/13 pages); dropped-field and wrong-route controls fail both checks. $0.70.

## CLAUDE.md lines that should change

- "Current state", D27 bullet, after "F2 MVC views (lma/uiport, lma/paths/f2_razor, `lma ui-port`)":
  add "; F2 Blazor target, static SSR (lma/paths/f2_blazor, lma/uiport/blazor.py,
  `lma ui-port --target blazor`, structure check vs the Razor-views build), D28. Evidence:
  docs/evidence/f2-blazor".
- "Not built": replace "Blazor," with "Blazor interactivity (static SSR only),".
- "Frontend paths", F2: "F2 .NET -> .NET UI: Razor views (default) or a Blazor Web App with
  static SSR (`ui_target: blazor`), when the client wants to stay in C#."
- "Commands": `lma ui-port <target> --solution S --project P [--target razor|blazor]
  [--reference <Razor-views app>]` (F2).
- "Verification ladder" note (optional): "Blazor target: rung 6 stays not run; the render
  check plus a structure comparison with the Razor-views build cover the new side only."
