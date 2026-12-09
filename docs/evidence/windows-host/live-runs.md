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
- Database-backed runs: served and read live on 9 Dec (next section); writes, seeding and
  a row-by-row diff are not built.

## 9 Dec: SQL Server on the host

Image `lma-winhost-20261209-063931-5624` (family `lma-winhost`) adds SQL Server 2019 Express
(15.0.2000.5, default instance, engine only, Windows authentication). The install was first
tried on a throwaway VM as SYSTEM (setup took about 6 min, `Final result: Passed`), then baked.

Run: `uv run lma winhost run f2-capture --source workspaces/eshop-legacy/eShopModernizing@main/
eShopLegacyMVCSolution --solution eShopLegacyMVC.sln --project-dir src/eShopLegacyMVC --database
--page / --page /Catalog/Details/1 --page /Catalog/Edit/1 --page /Catalog/Create`
(no `UseMockData` override: the app's own default is `false`, so it used the database).
Result file: `live-eshop-sqlserver-run.json`; home page: `live-eshop-sqlserver-home.png`.

| What | Result |
|---|---|
| Connection string `CatalogDBContext` in the Web.config copy | pointed from `(localdb)\MSSQLLocalDB` to the VM's SQL Server, same database name |
| Database | created and seeded by the app itself (EF6 initialiser) under the app pool's account |
| Pages | 4 of 4 status 200: `/`, `/Catalog/Details/1`, `/Catalog/Edit/1`, `/Catalog/Create` |
| Snapshot before the page views | `Catalog` 12 rows, `CatalogBrand` 5, `CatalogType` 4, `__MigrationHistory` 1 |
| Snapshot after | identical row counts and checksums; `changed_by_capture` is empty |

What this does not show: no write was made, so the snapshot has not been seen to detect a
change live (unit-tested only). The checksum is SQL Server's `CHECKSUM_AGG(BINARY_CHECKSUM(*))`:
it can miss a change and skips text / xml / image columns; it is not the rung 4 row diff.
The pages were not compared with a migrated app in this run.

Problems on the way:

| Problem | Fix |
|---|---|
| "Current SQL Server Express" link now serves 2025 (whose LocalDB MSI failed in yesterday's bake) | pinned to the 2019 Express link |
| SQL Server setup cannot run inside a plain SSH session | it runs as SYSTEM (the bake); the trial used a scheduled task |
| A run VM never printed `LMA-READY` in 30 min (old image), and one run got no SSH answer (new image). Both VMs were deleted; the cause is unknown, the next attempt worked each time | none for the cause. Both errors now carry the last serial / SSH output, so a repeat can be diagnosed |
| My generated serve script had doubled braces | caught by a unit test before any VM ran it |

Cost 9 Dec, from the operation log: five VMs, 99.7 min in total (31.4 of them the VM that
never became ready, 39.8 the bake), about **$0.55** at $0.33/h; no bill read. Two images are
now stored (13.3 GB and 15.1 GB archive size); the 8 Dec image is superseded.

## 9 Dec: B2 recording against SQL Server

`lma modeb real-targets/eshop-legacy --repo eshop-mvc --windows-host` on GET and DELETE
`/api/Brands`: both verified, 9/9 cases each, on two separate VMs (41.5 VM minutes, about
$0.23). Details, files and limits: `../b2-sqlserver/README.md`. The mixed-mode switch and the
SQL Server restart inside an SSH session worked on the first try on both VMs.
