# Plan: the agent end to end (build order 3 to 6)

Asked for on 2026-12-06: "build the whole agent end to end ... don't ask me any question".
CLAUDE.md "Open decisions" are therefore not asked. Each one is settled with the safest
default and logged in DECISIONS.md, so it can be changed later:

| Open decision | Default taken here | Why it is safe |
|---|---|---|
| Graph store | Stay on Neo4j behind GraphStore | No change |
| Windows build host | None. Legacy .NET Framework code is read, not built or run | "Reading never depends on running"; the *target* (.NET 10) builds on Linux in Docker |
| Second model | No second model. Rung 5 of the ladder is reported as "not run" | Never claims a check that did not run |
| Traffic recording / DB snapshot | Only on our own synthetic targets (demo-targets); never on client data | Bootcamp rule: synthetic or public data only |

## End goal, made concrete

`lma migrate <target>` takes a legacy solution and produces a migrated copy, unit by unit,
on an isolated branch of a mirror. Each unit carries an evidence report listing only
checks that ran. Then:

- `lma catchup` brings later legacy commits across.
- `lma deliver` turns verified units into small reviewable PR bundles plus strangler
  routes.
- Mode B (PHP to FastAPI) does the same, gated by recorded behaviour.
- Optimization runs only after parity, on a sandbox copy, with before/after timings.

## Phases (each: tests first, `make verify`, a local commit)

| # | Phase | Main files |
|---|---|---|
| P1 | Migration fixture: a .NET 4.x solution with tests, a deterministic-only unit, a unit that needs an agent fix, and a human-review unit | `tests/fixtures/dotnet/migrate-solution/` |
| P2 | Work units in dependency order + durable job table (Postgres; in-memory for unit tests) | `lma/migrate/units.py`, `lma/migrate/jobs.py` |
| P3 | Mirror + migration branch + one git worktree per unit; the client checkout is never written | `lma/migrate/workspace.py` |
| P4 | B1 deterministic upgrade: SDK-style csproj with the original compile list, package map, framework-reference map, SqlClient rename, Web.config to appsettings.json | `lma/paths/b1_dotnet10/upgrade.py`, `package_map.yaml` |
| P5 | Sandbox: restore (network, feed only), then build and test with `--network none` in `dotnet/sdk:10.0`; parse diagnostics and test results | `lma/migrate/sandbox.py` |
| P6 | Verification ladder + preservation check (every legacy method still exists) + guards against cheating (tests not weakened, compile list not shrunk) + evidence report per unit | `lma/verification/` |
| P7 | Agent fix loop: a ClaudeSDKWorker with worktree-confined file tools, `build` and `run_tests`; retry cap, no-progress detection, cost cap; a per-unit LangGraph with a human gate | `lma/migrate/worker_tools.py`, `lma/migrate/loop.py`, `lma/migrate/graph.py` |
| P8 | `lma migrate` CLI end to end: the fixture, then eshop-legacy | `lma/cli.py` |
| P9 | Environment resolver: runtime profile per repo, catalogue of recipes, fallback ladder, labels | `lma/envresolver/` |
| P10 | Catch-up on legacy commits: changed files to units to nothing / catch-up unit / rebase; schema changes go to a human | `lma/migrate/catchup.py` |
| P11 | Memory: project memory + cross-project playbook (promoted only after verified success), fed into worker prompts | `lma/memory/` |
| P12 | Delivery: PR bundle per verified unit (patch, description, evidence), YARP strangler routes | `lma/delivery/` |
| P13 | Mode B, PHP to FastAPI on demo-targets: behaviour spec per endpoint, recorded legacy behaviour (PHP in Docker, synthetic DB), generated FastAPI, replay + normalised diff | `lma/modeb/` |
| P14 | Optimization execution: a report's query rewrite / index on a sandbox copy, parity of results + before/after timings, a reviewed script (never applied) | `lma/optimize/` |
| P15 | Docs, DECISIONS, CLAUDE.md current state, demo-ready | `docs/` |

## Rules kept (CLAUDE.md "Do not")

- Web Forms, server WCF, Remoting, COM and binary-only units are never auto-migrated. They
  wait at a human gate (`lma migrate --approve <unit>`).
- A unit is "verified" only if the compile and test rungs ran and passed, with tests that
  were not weakened. A unit with no tests is reported as "compiles", never as "verified".
- No numbers that were not measured. No changes to client source or databases.
