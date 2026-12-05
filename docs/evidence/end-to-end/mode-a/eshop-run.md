# Migration run: eshop-legacy / eshop-mvc

B1 .NET Framework -> .NET 10. Legacy cutoff `63bc9ec4414d`, migration branch head `c3adaf9f7cd4`. Worker: claude_sdk (claude-opus-5-5). Agent cost $1.96. 2026-12-05T21:10:53+00:00 -> 2026-12-05T21:18:25+00:00. Command: `lma migrate real-targets/eshop-legacy --repo eshop-mvc --solution eShopLegacyMVC.sln --max-attempts 2 --unit-budget 4 --run-budget 12`.

Status meanings: verified = builds and the existing tests that cover it pass, guards clean; compiles = builds, no test covers it; needs-review = builds but a guard fired; gated = waits for a person; blocked = a dependency is not migrated.

| Status | Units |
|---|---:|
| compiles | 3 |

| # | Unit | Kind | Status | Attempts | Cost | Detail |
|---:|---|---|---|---:|---:|---|
| 0 | eShopLegacy.Utilities | library | **compiles** | 1 | $0.08 | rung 1 compile passed |
| 1 | eShopLegacyMVC | mvc | **compiles** | 1 | $1.88 | rung 1 compile passed |
| 2 | eShopPorted | library | **compiles** | 0 | $0.00 | rung 1 compile passed |
