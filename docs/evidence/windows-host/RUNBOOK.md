# Runbook: the Windows host on GCP

The Windows host runs what Linux Docker cannot: MSBuild of .NET Framework solutions, the
legacy tests under vstest, and the legacy web app under IIS. One VM per run, deleted at
the end. Nothing in this repo has created a VM yet. Every command below was checked only
as a dry run.

## 1. Once, by you (Yash)

1. **Choose the project.** Use a project only for LMA runs, so a cleanup can never touch
   anything else. lma never reads or changes the gcloud default project. It passes
   `--project=` on every command.
   ```sh
   gcloud projects create <lma-project-id>                   # or pick an existing one
   gcloud billing projects link <lma-project-id> --billing-account=<ACCOUNT_ID>
   ```
2. **Enable the Compute Engine API.**
   ```sh
   gcloud services enable compute.googleapis.com --project=<lma-project-id>
   ```
3. **Billing guard (recommended).** Set a budget with an alert in the console
   (Billing > Budgets & alerts), for example $20 a month.
4. **Quota.** One run needs 4 vCPUs (e2-standard-4), 1 external IPv4 address and 64 GB of
   balanced persistent disk in one region. New projects usually have enough. To check:
   ```sh
   gcloud compute regions describe us-central1 --project=<lma-project-id> \
     --format="table(quotas.metric,quotas.limit,quotas.usage)"
   ```
5. **Permissions.** Your account needs `roles/compute.instanceAdmin.v1` and
   `roles/compute.securityAdmin` (firewall rules) on that project. Project Editor also
   works. The VM gets no service account, so `iam.serviceAccountUser` is not needed.
6. **A network of its own (recommended).** The `default` network has allow-SSH and
   allow-RDP rules open to the internet. lma adds a deny-all rule with a higher priority
   for its VMs, so this is safe. A separate network has no such rules at all:
   ```sh
   gcloud compute networks create lma-net --subnet-mode=auto --project=<lma-project-id>
   ```
7. **Fill in `.env`.** The names are in `.env.example`.
   ```
   LMA_WINHOST_PROVIDER=gcp
   LMA_GCP_PROJECT=<lma-project-id>
   LMA_GCP_ZONE=us-central1-a
   LMA_GCP_NETWORK=lma-net
   LMA_WINHOST_USD_PER_HOUR=<e2-standard-4 price in your region, from the pricing page>
   ```
8. **Check without spending.** These commands print what would run and execute nothing:
   ```sh
   uv run lma winhost plan
   uv run lma winhost run build --source tests/fixtures/dotnet/legacy-solution --solution Shop.sln --dry-run
   ```

## 2. Bake the golden image (once, optional, recommended)

Without a golden image, every run installs the tools at boot. That is slow (time not
measured). The bake installs:

- IIS with ASP.NET 4.8
- OpenSSH and the GCE SSH agent
- the .NET Framework 4.8 Developer Pack
- Build Tools 2022 (MSBuild, targeting packs 4.6.2-4.8.1, vstest)
- reference assemblies for 4.5-4.6.1
- NuGet and URL Rewrite
- SQL Server 2019 Express (default instance, Windows authentication)

It then shuts down (no GCESysprep) and the disk is saved as an image.

```sh
uv run lma winhost bake-image --dry-run   # review
uv run lma winhost bake-image             # builder VM, then image lma-winhost-<id>, builder deleted
# then in .env:
LMA_WINHOST_GOLDEN_FAMILY=lma-winhost
```

If the bake fails, the VM prints `LMA-BAKE-FAILED` on its serial port. lma then deletes
the builder and makes no image. To read the serial port during a bake:
`gcloud compute instances get-serial-port-output lma-bake-<id> --port=1 --project=<id> --zone=<zone>`.

## 3. Runs

Each command below creates a VM, uses it, and deletes it when the command ends.

| What | Command |
|---|---|
| .NET Framework fixture build | `uv run lma winhost run build --source tests/fixtures/dotnet/legacy-solution --solution Shop.sln` |
| eShop F2, legacy half only (captures) | `uv run lma winhost run f2-capture --source workspaces/eshop-legacy/eShopModernizing@main/eShopLegacyMVCSolution --solution eShopLegacyMVC.sln --project-dir src/eShopLegacyMVC --setting UseMockData=true --page / --page /Catalog/Details/1` |
| eShop F2 with rung 6 | `uv run lma ui-port real-targets/eshop-legacy --repo eshop-mvc --solution eShopLegacyMVC.sln --project eShopLegacyMVC --setting UseMockData=true --windows-host` |
| Mode A with the legacy test baseline (rung 2) | `uv run lma migrate <target> --solution <sln> --windows-host` |
| B2 recording of a .NET Framework app (no database) | `uv run lma modeb <target> --repo <repo> --windows-host` |
| The legacy app by hand (Enter stops it) | `uv run lma winhost run serve --source <dir> --solution <sln> --project-dir <web project dir>` |

Without `--windows-host`, these commands behave as before: the Windows steps are
reported as "waits for the Windows host".

Client code goes to the VM over scp as a tar. The tar leaves out .git, bin, obj and
packages. The code exists only on the VM's boot disk, which is deleted with the VM. Run
it on client code only where the client allows cloud processing (D25).

## 4. What it costs

`uv run lma winhost plan` prints the estimate for one run. It counts up to the
maximum lifetime (`LMA_WINHOST_MAX_MINUTES`, 120 by default). A run that ends earlier
costs less. Billing is per second, after a first minute.

| Item | Price | Source |
|---|---|---|
| Windows Server licence | $0.046 per vCPU-hour (e2-standard-4: $0.184 per hour) | cloud.google.com/compute/disks-image-pricing, read 2026-12-08. The page says "all other machine types" and does not name E2 |
| Balanced disk, 64 GiB | $0.000136986 per GiB-hour (about $0.0088 per hour) | same page |
| Golden image storage | $0.000068493 per GiB-hour (at most $3.20 a month for 64 GiB) | same page |
| The machine itself (e2-standard-4) | **not verified**: the VM pricing page renders its table with JavaScript and could not be read here. Enter it as `LMA_WINHOST_USD_PER_HOUR` | cloud.google.com/compute/vm-instance-pricing |
| External IPv4, egress, taxes | not included, not verified | |

Example for a 2-hour cap, without the machine price: licence $0.368 + disk $0.0175.

## 5. Teardown

- **Automatic.** Every run deletes the VM, its disk, its two firewall rules and its SSH
  key in a `finally` block. This also happens on errors, Ctrl-C and SIGTERM.
- **Server-side.** Each VM is created with `--max-run-duration=<LMA_WINHOST_MAX_MINUTES>m
  --instance-termination-action=DELETE`. Compute Engine deletes it even if lma dies.
- **Sweep.** This deletes `lma=run` and `lma=bake` VMs past their `lma-expires` label,
  and firewall rules whose VM is gone:
  ```sh
  uv run lma winhost cleanup            # expired only
  uv run lma winhost cleanup --all      # every lma VM in the project
  ```
- **Check by hand:**
  ```sh
  gcloud compute instances list --project=<id> --filter="labels.lma:*"
  gcloud compute firewall-rules list --project=<id> --filter="name~^lma-"
  gcloud compute images list --project=<id> --no-standard-images --filter="labels.lma=golden"
  gcloud compute images delete <image> --project=<id>   # golden image, if no longer needed
  ```
- **Everything at once:** `gcloud projects delete <lma-project-id>`, which works only
  because the project is used for nothing else.

## 6. Safety, in short

- **SSH.** A new ed25519 key for each run, deleted at the end. Host key pinned on first
  use, in a known_hosts file for that run only.
- **Firewall.**
  - Allow tcp:22 from your public IPv4 /32 only (priority 100).
  - Deny all other ingress (priority 200). This covers RDP, WinRM and everything else.
  - RDP is also turned off inside the VM.
  - The IIS site is bound to the VM's 127.0.0.1 and reached only through the SSH tunnel.
- **Credentials.** No service account on the VM, so code running there gets no Google
  credentials.
- **Labels.** `lma=run`, `lma-run=<id>`, `lma-expires=<unix time>`, `lma-purpose=<what>`.
- **The VM can reach the internet.** NuGet restore needs it. Client code running there
  could reach the internet during a run.
