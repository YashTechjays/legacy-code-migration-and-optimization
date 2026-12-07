# Proposed D28: the Windows host on GCP (built, not yet run live)

## D28 · 2026-12-08 · Windows host: GCP, per-run VM over SSH, behind `--windows-host`

- **Account: GCP.** The project is still open (ask Yash). lma reads it from
  `LMA_GCP_PROJECT` and passes `--project=` on every gcloud call. It never uses or
  changes the gcloud default project.
- **`lma/winhost`.**
  - A `WindowsHost` interface, `GcpHost` (gcloud CLI, no SDK) and `FakeHost`.
  - One VM per run: Windows Server 2022 (`windows-2022`), or the baked `lma-winhost`
    golden image. Default machine e2-standard-4.
  - It is deleted in a `finally`, and server-side by `--max-run-duration` with action
    DELETE.
  - `lma winhost cleanup` sweeps VMs past their `lma-expires` label.
- **Safety.**
  - A new SSH key for each run.
  - Firewall: allow tcp:22 from the operator's /32, deny all other ingress. RDP is off.
  - No service account on the VM.
  - Client code goes over scp and is deleted with the disk.
  - Only with `--windows-host`. Without it, behaviour is unchanged.
- **Wired in.**
  - Mode A rung 2: the legacy tests under vstest are the baseline. Every test that
    passed on .NET Framework must pass after the port.
  - F2 rung 6: legacy MVC 5 under IIS, reached through an SSH tunnel and a loopback
    forwarder (same origin), compared with Playwright.
  - B2: .NET Framework apps without a database provider. Apps with one stay gated: no
    seeded SQL Server on the host yet.
  - Env resolver: .NET Framework becomes "fully runs (on the Windows host)" when a host
    is configured.
- **Cost.** Only verified prices: the Windows licence at $0.046 per vCPU-hour, and the
  balanced disk. The machine price is entered by the operator, because the pricing page
  could not be read.
- **Not live yet.** Boot and bake times, the SSH agent creating the user, the eShop
  MSBuild / IIS / vstest steps and the real cost are unverified until the first run.

## CLAUDE.md lines that should change

- "Not built: Windows host runs (rungs 3/6 for .NET Framework, F2 parity; cloud VM decided,
  account open)" -> "Windows host built on GCP (`lma/winhost`, `lma winhost ...`,
  `--windows-host` on migrate / modeb / ui-port); not run live yet: the GCP project is
  still open."
- Decisions (D25): "Windows host: cloud Windows Server VM ... Which cloud account: still
  open" -> "Windows host: GCP (D28); which project: still open, ask Yash."
- Commands: add `lma winhost plan|up|run|down|cleanup|bake-image [--dry-run]` and
  `--windows-host` on `lma migrate`, `lma modeb`, `lma ui-port`.
- Repo layout: add `winhost/  # Windows host for .NET Framework runs (GCP VM per run)`.
- Open decisions: "Cloud account for the Windows VM" -> "GCP project for the Windows VM;
  per-client approval to send client code to it."
