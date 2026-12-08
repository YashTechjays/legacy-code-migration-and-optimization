# Windows host: first live runs (8 Dec 2026)

GCP project `lma-windows-host`, zone us-central1-a, e2-standard-4, golden image
`lma-winhost-20261208-085213-67b5` (family `lma-winhost`). Every number below was measured
in these runs. Every VM and firewall rule was deleted afterwards (checked with
`gcloud compute instances list` / `firewall-rules list` after each run).

## Results

| Run | Command | Result |
|---|---|---|
| Golden image bake | `lma winhost bake-image` | Sixth attempt succeeded; builder VM lived 22.6 min. IIS, .NET 4.8 Developer Pack, Build Tools 2022 (MSBuild 17.14.60.43110), NuGet, reference assemblies, URL Rewrite. No LocalDB |
| eShop legacy MVC build | `lma winhost run build --source <eshop-mvc checkout> --solution eShopLegacyMVC.sln` | restore 0, MSBuild 0, 0 errors, 54 warnings. Assemblies written by the run: `live-eshop-build-outputs.txt`. VM lived 2.9 min |
| Legacy app under IIS | `lma winhost run f2-capture ... --setting UseMockData=true` (5 pages) | 5 of 5 pages status 200; home page: `live-eshop-legacy-iis-home.png` |
| F2 rung 6, eShop MVC | `lma ui-port real-targets/eshop-legacy --repo eshop-mvc --solution eShopLegacyMVC.sln --project eShopLegacyMVC --setting UseMockData=true --windows-host` | **13/13 screens identical**: text 13, forms 13, links 13, interactions 13, screenshot 13 (worst 0.04%, threshold 1.00%). Legacy side: IIS on the VM. Agent cost $0.05. `live-eshop-f2-rung6-run.md`, `live-eshop-f2-rung6-evidence.md` |
| Teardown on SIGTERM | a `run serve` session killed with SIGTERM | VM and both firewall rules deleted |

The unit status in the F2 report stays `compiles`: rung 6 is recorded as passed, the other
rungs of the ladder did not run for this unit.

The fixture `tests/fixtures/dotnet/legacy-solution/Shop.sln` is a parsing fixture. Its first
"pass" on the host was the false one described below and it has not been rebuilt since, so
it is **not** counted as built.

## What the live runs broke, and the fix

| Found | Fix |
|---|---|
| Bake: SQL Server 2025 LocalDB MSI fails (error 1920, SQLWriter); the script then ended silently and the bake hung | LocalDB dropped from the image; a script that ends without its marker fails fast and the builder is deleted |
| Bake: vswhere lists no MSBuild after the Build Tools install | search the install folders as a fallback; diagnostics before failing |
| Bake: GCESysprep did not shut the builder down within 30 min | plain `Stop-Computer` (run VMs are single-use) |
| A killed bake left its VM running | SIGTERM now raises inside `host_session` / the bake, so teardown runs |
| `scp: Connection closed` | the image's OpenSSH has no `sftp-server.exe`; `scp -O` (legacy protocol) |
| **False pass**: build reported `ok` although MSBuild never ran (the job script still used vswhere only; the exit code was left over from NuGet) | no MSBuild = rc 127; a build counts only with MSBuild 0, restore 0 and assemblies written by this run (`build.outputs`) |
| Build log unreadable (UTF-16 from Windows PowerShell) | logs written as UTF-8; UTF-16 files are read as well |
| eShop: 25 compile errors. The project has `packages.config` and PackageReference items, and the solution lists an SDK-style project | build plan read from the checkout (`build_plan`): MSBuild `/t:Restore` for legacy projects with PackageReference items, SDK-style projects skipped and reported |
| Rung 6 "not run": `gcloud compute firewall-rules create` hit a read timeout (300 s) | none; reported as not run, nothing left behind, the rerun worked. gcloud calls are not retried |
| Rung 6 0/13: legacy pictures broken. ASP.NET builds absolute links from the IIS port (8080), the browser used 5080 | for rung 6 IIS serves on the browser's port |
| Rung 6: footer prints machine name + clock time | en-US timestamps normalised; the two machines' own names masked (exact names only, read from each side) |
| Rung 6: anti-forgery token value differs, and MVC 5 renders it where the view calls it while ASP.NET Core renders it at the end of the form | `__RequestVerificationToken` compared by presence only; every other field keeps value and position |
| Evidence writer crashed (`KeyError: 'hidden'`) on the F2 rung 6 result | the result carries the per-screen cases in the shape the writer reads |

Each normalisation has a negative control in `tests/unit/test_ui_parity.py` (a plain date, another
hidden field, another machine name, a missing token and swapped fields still differ).

## Cost

From the GCP operation log (insert to delete per VM): bake builders 180.0 min over six
attempts, run VMs about 43 min before the last F2 run, which added one VM of roughly the
same length as the earlier F2 runs (5 to 8 min). At about $0.33/h (machine $0.134023/h from
the Billing Catalog, Windows licence $0.184/h, disk about $0.009/h) that is an **estimate of
about $1.25 to $1.30**; no bill has been read. Image storage: at most $3.20 a month while the
golden image is kept. Model spend for the F2 runs today: under $0.35 (four runs, $0.05 to $0.10 each).

## Still not run

- Legacy tests under vstest on the host (`run tests`), and Mode A rung 2 against that baseline.
- B2 recording of a .NET Framework app (needs a seeded SQL Server on the host).
- `lma migrate --windows-host` and `lma modeb --windows-host` end to end.
- Any page that needs a database: eShop ran with its own `UseMockData=true` switch.
