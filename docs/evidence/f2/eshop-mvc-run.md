# UI port (F2): eshop-legacy / eShopLegacyMVC

F2 .NET UI -> ASP.NET Core Razor (.NET 10). Base: Mode A migration branch c3adaf9f7cd4 (workspaces/eshop-legacy/migration/eshop-mvc/mirror). Status **compiles**, 1 agent attempt(s), agent cost $0.08. 2026-12-07T07:28:10+00:00 -> 2026-12-07T07:29:05+00:00. Command: `lma ui-port real-targets/eshop-legacy --repo eshop-mvc --solution eShopLegacyMVC.sln --project eShopLegacyMVC --worker claude --max-attempts 3 --unit-budget 3 --setting UseMockData=true`.

- detail: rung 1 compile passed
- evidence: `workspaces/eshop-legacy/ui/eshop-mvc/evidence/ui-eshoplegacymvc.json`
- rule pack: views 9, rewrites 61, kept 74, not_converted 0, flags 1, human_flags 0
- render check (new side only): passed
