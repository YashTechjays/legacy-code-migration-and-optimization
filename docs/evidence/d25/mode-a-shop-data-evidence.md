# Evidence: Shop.Data (compiles)

Project `modea-d25b`, repo `shop`, unit `Shop.Data/Shop.Data.csproj` (library). Path B1. Legacy cutoff `f29e8d500dad`, branch `lma/unit/shop-data`, commit `d46a204ae379`. Generated 2026-12-06T06:52:12+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | 0 error(s), 0 warning(s) |
| 2 | existing tests covering the unit pass, unchanged | not run | no test project references this unit |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | not a UI unit, or UI parity runs are not built for this path |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- none fired
- methods: 3 legacy, 3 migrated

## Deterministic changes (rule pack)

- `Shop.Data/Shop.Data.csproj` (package): System.Data.SqlClient 4.8.6 -> Microsoft.Data.SqlClient 6.1.8
- `Shop.Data/Shop.Data.csproj` (framework): System.Configuration -> System.Configuration.ConfigurationManager 10.0.15
- `Shop.Data/Shop.Data.csproj` (csproj): SDK-style Microsoft.NET.Sdk, 1 compile item(s) kept
- `Shop.Data/OrderStore.cs` (rewrite): System.Data.SqlClient -> Microsoft.Data.SqlClient (1x)
- note: System.Data.SqlClient: Microsoft.Data.SqlClient defaults to Encrypt=true: check connection strings

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (2)

- `Shop.Data/OrderStore.cs`
- `Shop.Data/Shop.Data.csproj`
