# Windows host for .NET Framework runs (D25), on GCP

Status: **built and tested without a cloud. No VM has been created, and no money was
spent.** The GCP project is not chosen yet. Every gcloud command was checked as a dry run
or against a recording runner. The local parts were run for real in Docker: the loopback
forwarder, and the Playwright parity through it.

## What was built

| Piece | File |
|---|---|
| Interface (up / run / push / pull / tunnel / down / cleanup / bake), `host_session` (down always runs, also on Ctrl-C and SIGTERM) | `lma/winhost/base.py` |
| GCP implementation over the gcloud CLI (no SDK), plus ssh / scp / tar | `lma/winhost/gcp.py` |
| In-memory FakeHost for tests | `lma/winhost/fake.py` |
| Runner: subprocess, or a recorder for dry runs and tests | `lma/winhost/runner.py` |
| PowerShell: startup, golden-image bake, build, tests, IIS serve | `lma/winhost/scripts.py` (rendered in `scripts.md`) |
| Jobs: build, legacy tests and baseline compare, served legacy app | `lma/winhost/jobs.py` |
| Loopback forwarder container (the tunnel looks like a local app) | `lma/winhost/forward.py` |
| Cost estimate, from verified prices only | `lma/winhost/cost.py` |
| Settings and validation (`LMA_WINHOST_*`, `LMA_GCP_*`) | `lma/winhost/config.py`, `lma/config.py`, `.env.example` |
| CLI `lma winhost plan / up / run / down / cleanup / bake-image`, all with `--dry-run` | `lma/cli_winhost.py` |

## Where it plugs in

Each place below is used only with `--windows-host` and a configured host. Without them,
behaviour is unchanged.

- **Environment resolver** (`lma env`): with a host configured, .NET Framework repos move
  from rung 4 "client only" to rung 1 "fully runs (on the Windows host)". The note says
  no smoke test is recorded yet.
- **Mode A, rung 2** (`lma migrate --windows-host`, `lma/migrate/run.py::legacy_baseline`,
  `lma/migrate/loop.py::baseline_for`):
  - The legacy test projects run once under vstest on .NET Framework.
  - A migrated test project passes rung 2 only if every test that passed on legacy
    still passes, by name.
  - Tests that already failed on legacy are listed, and not counted against the port.
  - The evidence `tests.baseline` changes from the text "legacy tests not run" to the
    comparison.
- **F2, rung 6** (`lma ui-port --windows-host`, `lma/uiport/parity.py`, a hook in
  `RenderCheck.run`):
  - The legacy MVC 5 app is built and served under IIS on the VM (127.0.0.1:8080).
  - It is reached through `ssh -L` and a loopback forwarder on 127.0.0.1:5080, the same
    origin as the migrated app.
  - The same Playwright driver captures the pages the render check reached.
  - `ui_parity.compare_all` decides the result.
  - If the host fails, rung 6 is "not run" with the reason. It is never passed.
- **B2, rungs 3 and 4** (`lma modeb --windows-host`, `lma/modeb/sources/netfx_runtime.py`):
  - A `LegacyRuntime` that serves the app on the VM once per run. The Mode B driver is
    unchanged: it shares the forwarder's loopback.
  - `run_modeb` deletes the VM in its `finally`.
  - Gated: apps with a database provider. The synthetic database is the local MariaDB,
    and a seeded SQL Server on the host is not built.
  - Also gated: endpoints with outbound HTTP stubs.

## Measured here

| Check | Result |
|---|---|
| Unit tests `tests/unit/test_winhost.py` | 32 passed. They cover: lifecycle, cleanup on failed create / failed boot / failed bake, `--project` on every gcloud command, no `gcloud config`, firewall /32 + deny-all, ranges that are too wide or private refused, cost, scripts, FakeHost jobs, Mode A baseline, F2 rung 6, B2 gates, resolver labels, and a CLI dry run with `subprocess` patched to raise |
| Negative controls in the unit tests | A test that passed on legacy now fails or is missing: baseline `ok: False`, rung 2 fails. Legacy page text differs: rung 6 `0/1`. Host fails mid-run: rung 6 "not run" and no VM left alive |
| Integration `tests/integration/test_winhost_forward.py` (real Docker) | Passed. Through the forwarder: HTTP 200 with `Host: 127.0.0.1:5080`. Negative control (nothing behind the forwarder): no response |
| Integration `tests/integration/test_winhost_f2_parity.py` (real Docker + Playwright, FakeHost for the VM) | Identical pages: `2/2 screens identical: text 2, forms 2, links 2, interactions 2, screenshot 2 (worst 0.00%)`. Negative control (one word changed): `0/2 screens identical: text 0 ...`, problem `visible text differs: -Catalog; +Catalogue` |
| Installer URLs (HEAD, 2026-12-08) | 200 for: vs_buildtools.exe, NDP48-DevPack-ENU.exe, nuget.exe, rewrite_amd64_en-US.msi, and the SQL Express bootstrapper (it now serves SQL2025-SSEI-Expr.exe). The NuGet reference-assemblies package net461 1.0.3 exists. Nothing was downloaded or installed |
| Image family | `gcloud compute images list --project windows-cloud` (read-only): `windows-2022` is windows-server-2022-dc-v20261117, 50 GB |

Live spend: **$0** (no model calls, no cloud resources).

## Dry-run outputs (every command a real run would execute, in order)

- `dry-run-eshop-f2-parity.txt`: the eShop MVC legacy side of F2 rung 6. It runs keygen,
  operator IP, two firewall rules, the VM, the serial-port wait, SSH, the code push,
  MSBuild, IIS serve, the tunnel, the forwarder, Playwright, and then deletes everything.
- `dry-run-fixture-build.txt`: the .NET Framework fixture `Shop.sln` build.
- `dry-run-plan.txt`: plan and cost. `dry-run-cleanup.txt`: the sweep.
  `dry-run-bake-image.txt`: the golden image.
- `scripts.md`: the PowerShell the VM would run.

The dry runs use a placeholder project (`your-gcp-project`) and documentation IP
addresses (203.0.113.10, 198.51.100.7). Job outputs in a dry run are simulated as
exit 0, and the output says so.

## Not done, not verified

- **No live run.** These are unverified until the first real run:
  - Windows boot time and bake time.
  - The Google SSH agent creating the `lma` user from `ssh-keys` metadata. The GCP
    Windows-SSH page documents `enable-windows-ssh` and the specialize command, but not
    the user creation.
  - MSBuild of eShop on Build Tools 2022, IIS serving it, and vstest discovery.
  - The cost of a real run.
- **Machine price** for e2-standard-4: not read (the pricing page needs JavaScript). The
  operator enters it.
- **B2 with a database** (every eShop app uses SQL Server): still gated. It needs SQL
  Server on the host, seeded with the sandbox rows, and a SQL Server table diff.
- **The VM can reach the internet** (needed for NuGet). The forwarder container uses the
  default bridge network, so the Playwright / driver container that shares it is not
  `--network none` for .NET Framework recordings.
- **Host key** is trust-on-first-use, in a known_hosts file for that run only. Host keys
  are not read from guest attributes.
- `lma winhost up` leaves a VM running until `down` or until its maximum lifetime.
  Prefer `run`.
