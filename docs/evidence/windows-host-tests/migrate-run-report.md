# Migration run: migrate-solution / shop

B1 .NET Framework -> .NET 10. Legacy cutoff `09fcc3411277`, migration branch head `fa5fb640ec28`. Worker: claude_sdk (claude-opus-5-5). Agent cost $0.20. 2026-12-09T21:09:07+00:00 -> 2026-12-09T21:10:15+00:00. Command: `lma migrate tests/fixtures/dotnet/migrate-solution.manifest.yaml --solution Shop.sln --windows-host --force`.

Status meanings: verified = builds and the existing tests that cover it pass, guards clean; compiles = builds, no test covers it; needs-review = builds but a guard fired; gated = waits for a person; blocked = a dependency is not migrated.

| Status | Units |
|---|---:|
| compiles | 1 |
| gated | 1 |
| verified | 3 |

| # | Unit | Kind | Status | Attempts | Cost | Detail |
|---:|---|---|---|---:|---:|---|
| 0 | Shop.Core | library | **verified** | 0 | $0.00 | rung 1 compile passed, rung 2 tests passed |
| 1 | Shop.Data | library | **compiles** | 0 | $0.00 | rung 1 compile passed |
| 2 | Shop.Export | library | **verified** | 1 | $0.20 | rung 1 compile passed, rung 2 tests passed |
| 3 | Shop.Core.Tests | test (tests) | **verified** | 0 | $0.00 | rung 1 compile passed, rung 2 tests passed |
| 4 | Shop.Web | webforms | **gated** | 0 | $0.00 | needs a person: webforms |
