# B2 recording against SQL Server (9 Dec 2026)

A .NET Framework app that uses SQL Server can now be recorded and replayed by Mode B. The
sandbox database is the app's own database on the Windows VM's SQL Server
(`lma/modeb/sqlserver.py`, D28 addendum 2).

Command, run twice:

    uv run lma modeb real-targets/eshop-legacy --repo eshop-mvc --windows-host \
      --endpoint "GET /api/Brands" --endpoint "DELETE /api/Brands" --no-phpstan --no-rector

## Results

| Run | VM | Result |
|---|---|---|
| 1 (`run-1-first-port.md`) | `lma-run-20261209-103018-08e1`, 26.6 min | both endpoints ported in one attempt each, 9/9 recorded cases identical (3 hidden each). Status was `needs-review` only because rung 7 compared timings across the tunnel (median 1808.5 ms vs 931.9 ms); that comparison is now "not run" on this path |
| 2 (`run-2-fresh-vm-replay.md`) | `lma-run-20261209-105920-eb81`, 14.9 min | new VM, new database, new recording; the ports from run 1 replayed without the agent: both **verified**, 9/9 each |

Baseline read from the live database in both runs: `Catalog` 12 rows, `CatalogBrand` 5,
`CatalogType` 4; `__MigrationHistory` left out; three sequences. Recorded statuses: 200, 400,
404 (GET) and 200, 400, 404, 405 (DELETE). Agent cost of run 1: $0.57 API-equivalent (local
Claude login, claude-opus-5-5). VM time 41.5 min, about $0.23 at $0.33/h (operation log, no
bill read). Both VMs deleted; no firewall rule left.

Files: the two evidence reports, `recording-get-api-brands.json` (run 2), `port/` (the
generated FastAPI modules).

## What the tests cover

- `tests/integration/test_modeb_sqlserver_sandbox.py`, run against SQL Server 2022 in a local
  container (amd64, emulated; removed afterwards): baseline (identity, sequence, rowversion and
  computed columns left out, binary, datetime), every case starting from the same state (same
  new ids and sequence value three times), the row diff of an insert and a delete, replay
  5/5, and a negative control (same responses, a different row written: fails on rung 4).
  It needs `LMA_TEST_MSSQL_*` and is skipped without them.
- `tests/integration/test_modeb_sql_link.py`: the link reaches the tunnel on 127.0.0.1:1433 and
  has no other way out.
- `tests/unit/test_modeb_sqlserver.py`: login job scope and input checks, password never in
  errors, logs or payloads, harness and runtime wiring.

## Limits

- Both live endpoints only read. A write was not recorded live: eShop's write actions need an
  anti-forgery token (not built). Reset and row diff on writes are shown by the integration
  test only, on SQL Server 2022, not on the VM's 2019 Express.
- The seed is the app's own data. Synthetic boundary rows are not generated for SQL Server.
- One SQL Server database per app. State the app keeps in memory (eShop's hi-lo id block) is
  not reset between cases.
- Baseline is capped at 5000 rows. datetime2 values keep microseconds, not 100 ns.
- Rung 7 does not run on this path.
