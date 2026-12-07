# UI port (F2): blz-eshop-legacy / eShopLegacyMVC

F2 .NET UI -> Blazor Web App, static SSR (.NET 10). Base: Mode A migration branch c3adaf9f7cd4 (workspaces/blz-eshop-legacy/migration/eshop-mvc/mirror). Status **needs-review**, 1 agent attempt(s), agent cost $0.40. 2026-12-07T20:26:25+00:00 -> 2026-12-07T20:28:51+00:00. Command: `lma ui-port workspaces/_blz-targets/eshop --repo eshop-mvc --solution eShopLegacyMVC.sln --project eShopLegacyMVC --worker claude --max-attempts 3 --unit-budget 3 --setting UseMockData=true`.

- detail: 2 UI item(s) need a person: client-script Create.cshtml:1; client-script Edit.cshtml:1
- evidence: `workspaces/blz-eshop-legacy/ui-blazor/eshop-mvc/evidence/blazor-eshoplegacymvc.json`
- rule pack: views 7, components 7, pages 5, rewrites 166, via_ihtmlhelper 109, not_converted 0, flags 4, human_flags 2
- render check (new side only): passed
- structure vs the Razor-views build: identical
