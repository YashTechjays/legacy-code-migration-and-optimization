# UI port (F2): mvc-views / Shop.Mvc

F2 .NET UI -> ASP.NET Core Razor (.NET 10). Base: legacy cutoff (no Mode A migration for this repo yet). Status **needs-review**, 1 agent attempt(s), agent cost $0.31. 2026-12-07T07:29:57+00:00 -> 2026-12-07T07:37:01+00:00. Command: `lma ui-port tests/fixtures/dotnet/mvc-views.manifest.yaml --project Shop.Mvc --worker claude --max-attempts 3 --unit-budget 2`.

- detail: C#: 1 legacy method(s) missing; 4 UI item(s) need a person: htmlhelper-extension HtmlExtensions.cs:8; child-action-only HomeController.cs:39; htmlhelper-extension-call Index.cshtml:7; child-action _Layout.cshtml:11
- evidence: `workspaces/mvc-views/ui/shop/evidence/ui-shop-mvc.json`
- rule pack: views 6, rewrites 18, kept 4, not_converted 1, flags 6, human_flags 4
- render check (new side only): passed
