# Existing tests on .NET Framework (Windows host) and Mode A rung 2

Run 9 Dec 2026 (UTC), GCP project `lma-windows-host`, one VM per run, each deleted at the end.
Nothing here was run more than the times stated.

## What was added

- **Test adapters** (`lma/winhost/testadapters.py`). vstest.console finds no tests without the
  adapter of the project's test framework. The framework and its version are read from
  `packages.config` / the project file (NUnit 2, 3, 4; xunit; MSTest v1, v2). The adapter is
  installed on the VM under `C:\lma\adapters` (outside the pushed source) and passed with
  `/TestAdapterPath`. Unknown framework or unreadable version: the project is not run and the
  reason is recorded.
- **Solutions without configurations.** MSBuild exits 0 and builds nothing from a `.sln` with no
  `ProjectConfigurationPlatforms` section (first live run, below). Such a solution is now built
  project by project.
- **Baseline matching** (`compare_baseline`). Tests are matched by class + test name when both
  TRX files give the class. NUnit 2 prints a decimal argument as `2.344m`, NUnit 3 prints
  `2.344d`: a parameterised case is matched again without numeric type suffixes, then per method
  only when both sides have the same number of cases. Both loose matches are counted in the
  evidence.
- An empty TRX is "vstest found no tests", not a test run.
- `lma winhost run` writes the full result to `runs/winhost-<job>-<time>.json`.

## Live runs

| # | What | Result |
|---|---|---|
| 1 | fixture `migrate-solution`, legacy tests | build "ok" refused: MSBuild exit 0, no assemblies (solution without configurations) |
| 2 | same, after the fix | built; `Shop.Core.Tests` 6/6 passed on .NET Framework 4.7.2 (NUnit 2.6.4, NUnitTestAdapter 2.3.0) |
| 3 | `lma migrate ... --windows-host` (old workspace) | rung 2 **failed**: 4/6 matched, 2 parameterised cases "missing" (`m` vs `d` argument text) |
| 4 | same, clean workspace, after the matching fix | `Shop.Core.Tests` **verified**: 6/6 on .NET 10 and 6/6 of the tests that passed on .NET Framework still pass (2 matched without numeric suffix); Shop.Core and Shop.Export verified by it; agent $0.20 API-equivalent |
| 5 | Orchard (real, 88 projects), two test projects | solution built on the VM; `Orchard.Core.Tests` 45/45; `Orchard.Framework.Tests` 781 passed, 5 failed, 5 not run, of 791 |

Run 5 is the legacy side only: Orchard has not been migrated, so there is no rung 2 verdict for
it. Its 5 failures are all `DefaultDateFormatterTests.Parse*` (date parsing on this VM's
culture data); they are recorded as "failed on legacy" and would not count against a port.
The other Orchard test projects were not run.

Not measured: xunit and MSTest projects on the host (adapter choice is unit-tested only), VB
test projects, tests that need a database or IIS.

## Files

- `migrate-run-report.md` - run 4 report.
- `shop-core-tests-rung2.json` - rungs 1-2, every case and the baseline comparison (run 4).
- `orchard-legacy-tests.json` - run 5 counts, the 5 failing and 5 not-run tests.

## Cost

Five VMs, about 43 minutes in total by the GCP operation log (create to delete), about $0.24 at
the $0.33/h entered for e2-standard-4 + Windows. Estimated from the log; the bill was not read.
No VM and no lma firewall rule was left.
