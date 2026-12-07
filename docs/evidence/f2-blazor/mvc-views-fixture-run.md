# UI port (F2): blz-mvc-views / Shop.Mvc

F2 .NET UI -> Blazor Web App, static SSR (.NET 10). Base: legacy cutoff (no Mode A migration for this repo yet). Status **needs-review**, 1 agent attempt(s), agent cost $0.30. 2026-12-07T20:17:39+00:00 -> 2026-12-07T20:19:42+00:00. Command: `lma ui-port workspaces/_blz-targets/mvc-views --project Shop.Mvc --worker claude --max-attempts 3 --unit-budget 2 --reference workspaces/mvc-views/ui/shop/run/ui-shop-mvc/app`.

- detail: 5 UI item(s) need a person: htmlhelper-extension HtmlExtensions.cs:8; child-action-only HomeController.cs:39; client-script Contact.cshtml:1; htmlhelper-extension-call Index.cshtml:7
- evidence: `workspaces/blz-mvc-views/ui-blazor/shop/evidence/blazor-shop-mvc.json`
- rule pack: views 4, components 4, pages 3, rewrites 41, via_ihtmlhelper 10, not_converted 0, flags 7, human_flags 5
- render check (new side only): passed
- structure vs the Razor-views build: identical
