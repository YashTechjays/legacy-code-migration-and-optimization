# DRAFT: Migrate Shop.Data to .NET 10 (B1)

`Shop.Data/Shop.Data.csproj` (library), migrated on `lma/migration` from legacy `60f981ffdce4` (`lma/ported`).

- Status from the checks: **compiles** (not proven: draft until a person signs it off)
- Size: 2 file(s), +12 / -20 lines
- Merge after: Shop.Core

## A person must review

- rung 2 not proven: 

## Files

- `Shop.Data/OrderStore.cs`
- `Shop.Data/Shop.Data.csproj`

## Rollback

Revert this PR (`git revert -m 1 <merge>`), or `git apply -R change.patch`. Units that depend on this one must be reverted first.

---

# Evidence: Shop.Data (compiles)

Project `catchup-demo`, repo `shop`, unit `Shop.Data/Shop.Data.csproj` (library). Path B1. Legacy cutoff `b8b04793ab20`, branch `lma/unit/shop-data`, commit `b15f86701e2d`. Generated 2026-12-05T21:30:46+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | 0 error(s), 2 warning(s) |
| 2 | existing tests covering the unit pass, unchanged | not run | no test project references this unit |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved yet (open decision: Gemini pending client approval) |
| 6 | UI parity | not run | not a UI unit, or UI parity runs are not built for this path |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- none fired
- methods: 3 legacy, 3 migrated

## Deterministic changes (rule pack)

- `Shop.Data/Shop.Data.csproj` (package): System.Data.SqlClient 4.8.6 -> Microsoft.Data.SqlClient 6.0.1
- `Shop.Data/Shop.Data.csproj` (framework): System.Configuration -> System.Configuration.ConfigurationManager 9.0.0
- `Shop.Data/Shop.Data.csproj` (csproj): SDK-style Microsoft.NET.Sdk, 1 compile item(s) kept
- `Shop.Data/OrderStore.cs` (rewrite): System.Data.SqlClient -> Microsoft.Data.SqlClient (1x)
- note: System.Data.SqlClient: Microsoft.Data.SqlClient defaults to Encrypt=true: check connection strings

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)

## Build

- final build: ok, 0 error(s), 2 warning(s)

## Files changed (2)

- `Shop.Data/OrderStore.cs`
- `Shop.Data/Shop.Data.csproj`

