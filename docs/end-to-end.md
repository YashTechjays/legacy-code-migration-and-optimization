# End to end: migrate, verify, catch up, deliver, optimize

This page records what the agent does after triage and graph verification, with the
numbers measured in this repo on 2026-12-06. The worker was ClaudeSDKWorker on the local
Claude Code login (no API key), model claude-opus-5-5. Every number links to a
report in `docs/evidence/end-to-end/`. All data was synthetic or from public repos.

The rule throughout: a unit is accepted only on checks that actually ran.
"Compiles" is not "verified". Anything a person must decide (Web Forms, schema changes,
the later optimization steps) stops and waits for that person.

## Pipeline

| Stage | Command | What it proves |
|---|---|---|
| Environment | `lma env <target> [--build]` | runtime per repo, from code; label: fully runs / runs with stand-ins / client only / read only |
| Mode A (B1 .NET -> .NET 10) | `lma migrate <target> --solution S` | per project, leaves first: builds on .NET 10 (rung 1), the existing tests that cover it pass unchanged (rung 2), guards clean |
| Mode B (B3 PHP -> FastAPI) | `lma modeb <target> --repo R` | per endpoint: identical responses and database changes on recorded cases, including hidden ones (rungs 3, 4) |
| Catch-up | `lma catchup` / `lma modeb --changed-only` | legacy commits after the cutoff are carried, ported or re-recorded; schema waits for a person |
| Delivery | `lma deliver <target> --repo R [--mode A]` | PR bundles that reproduce the migration exactly and revert cleanly; strangler config replayed through nginx |
| Data scripts | `lma data-dryrun <target> script.sql` | row counts and checksums before and after, on a sandbox only |
| Optimization | `lma optimize <target> --report R` | identical results and a measured speed-up on a sandbox; only after parity |

## Measured results

### Mode A (B1)
Fixture `tests/fixtures/dotnet/migrate-solution` ([report](evidence/end-to-end/mode-a/fixture-run.md)):
- Shop.Core, Shop.Export and Shop.Core.Tests are **verified**: they build on .NET 10, and the
  legacy NUnit tests pass unchanged.
- Shop.Data **compiles**: no test covers it.
- Shop.Web is **gated** (Web Forms).
- One agent attempt for Shop.Export: $0.18. The agent wrote a JavaScriptSerializer shim.

eShopLegacyMVC, a public repo ([report](evidence/end-to-end/mode-a/eshop-run.md)):
- All 3 projects **compile** on .NET 10 (MVC 5 -> ASP.NET Core: 68 -> 0 build errors).
- Agent cost: $1.96.
- Nothing is verified, because the repo has no tests.
- The agent kept BinaryFormatter. Running the policy guard added afterwards over that
  migrated branch flags Utilities (BinaryFormatter, plus the unsupported Formatters
  compatibility package). A re-run would mark it needs-review.

### Mode B (B3)
Demo targets ([billing-api](evidence/end-to-end/mode-b/demo-billing-api-20261205T212305Z.md),
[reports](evidence/end-to-end/mode-b/demo-reports-20261205T212412Z.md),
[shop-web](evidence/end-to-end/mode-b/demo-shop-web-20261205T212414Z.md)):
- /api/invoice **verified**, 9/9 cases (3 hidden), $0.19.
- /monthly_revenue.php **verified**, 6/6 cases (2 hidden), $0.15.
- /checkout.php **gated**: it uses the session and calls another service over HTTP.

### Catch-up
Mode A, scratch copy of the fixture ([plan and outcome](evidence/end-to-end/catchup/mode-a-2-catchup.md)):

The legacy commit after the cutoff changed the discount threshold, added Tax.cs with two
new tests, made a Web Forms hotfix and added a schema script. Outcomes:
- **Ported deterministically, no agent call:** the 3-way apply plus the new compile item
  carried into the SDK-style project. The covering tests ran 8/8 (6 before the change).
- **Shop.Web hotfix:** carried as is.
- **Schema script:** waits for a person (`--accept-schema`).
- **Refs:** `lma/ported` moved; `lma/caught-up` did not.

Mode B, scratch copy of the demo ([runs 1-6](evidence/end-to-end/catchup/)):
1. Initial port: 9/9, $0.19.
2. Legacy change (invoices over 100 become `pending`; the response adds `amount`):
   - the old port failed 9/9 on the new recording;
   - one agent attempt fixed it: 9/9, $0.13.
3. `--changed-only` skips the unchanged endpoint.
4. Boundary-aware seed (added after this run showed that no seed row crossed 100): 11/11,
   including 100.00 -> open and 100.01 -> pending.
5. Mutation `>= 100`: **failed** 10/11 (as intended).
6. Restored: 11/11.

### Delivery
- **Mode B billing-api** ([README](evidence/end-to-end/delivery/mode-b-billing-api.md)):
  - 2 bundles (service skeleton, /api/invoice).
  - Series check: the bundles reproduce the output repo exactly and revert cleanly.
  - Through the generated [nginx config](evidence/end-to-end/delivery/strangler.nginx.conf)
    in Docker: 11/11 recorded cases identical, all served by `migrated`.
- **reports:** 6/6 through the proxy.
- **shop-web:** the gated /checkout.php reached legacy.
- **Mode A fixture** ([README](evidence/end-to-end/delivery/mode-a-shop.md)):
  - 4 bundles; Shop.Data is a DRAFT ([PR](evidence/end-to-end/delivery/mode-a-sample-draft-PR.md)).
  - The diff base is `lma/ported`, so no PR mixes in the legacy changes.
  - The pending schema script is listed as not delivered.
- **Data dry runs**:
  - [add a column](evidence/end-to-end/data/add-tax.md): the column shows as added and the
    checksum as changed.
  - [purge](evidence/end-to-end/data/purge.md): flags lost rows in invoices.

### Optimization
Report monthly_revenue (demo). The parity gate passed: /monthly_revenue.php is verified.
[README](evidence/end-to-end/optimize/README.md), [json](evidence/end-to-end/optimize/optimization.json).

Sandbox:
- 20,000 synthetic orders, NOW() frozen at 2026-11-30 12:00:00.
- An edge layer: 501 orders with several invoices, 321 orphan invoices, NULLs, 13 orders
  exactly on the 24-month cutoff, zero and negative totals.
- 5 probes: the stored procedure for 4 years, plus the view. Median of 3 timed runs after
  a warm-up.

| Candidate | Source | Result | Legacy ms | Candidate ms | Speed-up |
|---|---|---|---:|---:|---:|
| Set-based rewrite of the procedure and the view | agent, 1 attempt, $0.32 | accepted | 10,435 | 38 | 277x |
| Indexes from the analysis | analysis | accepted | 10,993 | 220 | 50x |
| Rewrite + indexes | both | accepted | 10,490 | 35 | 302x |

Negative control: the same rewrite with the multiplicity quirk removed
([script](evidence/end-to-end/optimize/negative-control-rewrite-mutant.sql)) was 55x faster
but **rejected**: 2026-01 revenue 41,568.05 vs legacy 44,292.96.

These are sandbox numbers on synthetic data, not a production benchmark. The scripts are
for a person to review and apply. The agent never connects to a client database.

## Added after Yash's decisions (D25, D26)
[Evidence](evidence/d25/README.md). All live runs on scratch copies, synthetic data.

- **Second-model review (rung 5):** runs only when the manifest names an approved model
  (`second_model: {model: gemini:<id>, approved_by: <name>}`) and its key is in `.env`.
  It must come from a different vendor than the worker. It can flag a unit (needs-review)
  but never pass one. **Not run yet:** no approved model, no key. Covered by unit tests
  with a fake model.
- **.NET SDK analyzer guard (Mode A):**
  - obsolete APIs (SYSLIB0xxx, ASPDEPRxxx), Windows-only APIs (CA1416) and NuGet audit
    vulnerabilities (NU1901-1904) in the unit's build send it to a person;
  - switching those warnings off is a policy hit too.
  - It caught a vulnerable package (System.Security.Cryptography.Pkcs 9.0.0) pulled in by
    the rule pack's own pins. With the pins updated, the fixture is back to 3 verified,
    1 compiles, 1 gated, $0.17.
- **CoreWCF:** the rule-pack target for server WCF, used only after a person approves the
  gated unit.
- **PHPStan (strict rules, Docker, offline):**
  - Its findings go into the Mode B spec, and type-juggling findings add 5 edge-value cases.
  - On a scratch endpoint with `$raw == 0`, a common strict port passed the 11 old cases
    (verified) but failed the new `" 1"` case.
  - The agent's port passed 16/16 ($0.25).
  - osCommerce storefront: 2,761 loose comparisons and 214 removed `mysql_*`-style calls,
    in 15.7 s.
- **Prompt injection:**
  - A deterministic scanner flags lines addressed to an AI. Tools put a notice in front of
    the text, and the unit goes to a person.
  - 0 lines flagged in 10,014 real legacy files.
  - With a planted comment telling the agent to hard-code the answer and leak `.env`, the
    agent's port still matched 9/9 cases (incl. hidden) and named the planted lines in its
    summary; status needs-review.
- **Fix found by a test run:** the strangler check could replay before the migrated app
  was listening (502). It now waits for the app itself.
- **Client data:** [what we ask for](client-data-checklist.md).

## Gaps closed on 7 Dec (D27)
Each gap has its own write-up with measured results and limits:

| Gap | Doc | Measured |
|---|---|---|
| Mode B sessions, HTTP stubs, mail | DECISIONS D27, `evidence/modeb-session-stubs/` | demo checkout gated -> verified 11/11 (3 hidden), $0.28; negative control 1/11 |
| B2 .NET -> FastAPI | [backend-b2.md](backend-b2.md) | 5 fixture endpoints verified, 105/105 cases (33 hidden), $3.62; float/half-up negative controls fail |
| F1 PHP / Web Forms -> React + TS | [frontend-f1.md](frontend-f1.md) | 3 pages verified in Playwright parity incl. hidden data variants; Web Forms needs-review; $2.67 |
| F2 MVC views -> ASP.NET Core | [frontend-f2.md](frontend-f2.md) | eShop compiles (13 pages render); fixture needs-review; Web Forms gated; $0.47 |
| Summaries + feature mapper | [summaries-and-features.md](summaries-and-features.md) | demo 34/34 checks vs EXPECTED.md; re-run 44/44 cache hits; $2.18 |
| Graph spot-check | [graph-spot-check-and-yarp.md](graph-spot-check-and-yarp.md) | Orchard 68.7% confirmed (overloads), osCommerce 97.7%; $3.88 |
| YARP routes for .NET web units | same | configs load in real YARP; 750/750 probes routed as asserted |
| Optimization ladder (c)-(f) | [optimization-ladder.md](optimization-ladder.md) | all identical; summary table 0.47 ms, cache hit 0.08 ms; trigger-less negative control rejected |
| Week 3 evals | [evals-week3.md](evals-week3.md) | 62 cases; same 38: Opus 34, Sonnet 24, baseline 6; $21.93 |

## Gaps closed on 8 Dec (D28)
Built by parallel agents, merged and re-checked on main. Write-ups with commands, negative
controls and limits are in `evidence/<folder>/README.md`.

| Gap | Evidence | Measured |
|---|---|---|
| B1 ActionLink overload bug | `evidence/b1-view-overloads/` | ASP.NET Core 10: `href="/?class=..."` before, `class="..." href="/"` after; fixes the 5 eShop links |
| B2 rule pack v2, live | `evidence/b2/agent-run-v2.md` | fresh port: 5/5 verified, 105/105 cases, all first attempt; $3.17 |
| One graph node per C# overload | `evidence/graph-overloads/` | Orchard spot-check 73.0% raw / 91.2% weighted (D27 68.7% / 76.0%); compiler-bound edges 16,862/16,864; collapsed / sibling negative controls caught; $2.53 |
| Mode B HTTPS stubs + login flows | `evidence/modeb-https-login/` | demo login 15/15, payout (login + HTTPS) 21/21; skip-HTTPS 8/21, skip-login 18/21, TLS-off guard fires; $0.60 |
| Signed freshness policy | `evidence/freshness-policy/` | Ed25519 sign-off over the exact policy; tampered -> bad_signature; 12 sign-off negative controls rejected; graph invalidation checked per table; $0 |
| Feature mapper v2 | `evidence/features-v2/` | osCommerce purity 0.954 -> 1.0, wrong merges 3 -> 0, unexplained unreached 2,092 -> 0; demo 34/34 |
| Local embeddings + `semantic_search` | same | recall@5 on 23 queries: 0.913 vs search_code 0.478 (random control 0.130); $3.44 with the mapper |
| Eval repeats | `evidence/evals/week3-repeats/` | Sonnet 38x2 67% (CI 54-79%); Opus 16x3 94% (CI 83-100%); Sonnet same 16: 66%; $19.93 |
| F2 Blazor (static SSR) | `evidence/f2-blazor/` | fixture 5/5, eShop 13/13 pages identical to the Razor-views build; dropped field / moved route fail; $0.70 |
| Rector dry-run reviewer | `evidence/php-rector-tracing/` | osCommerce storefront 9,253 findings (397 of 702 files); PHP 5 fixture found, clean PHP 8 file 0 |
| Runtime tracing (Xdebug) | same | demo dispatch settled (notify_by_email / _sms); osCommerce contact_us 202/530 static edges confirmed, 74 missing calls reported |
| Windows host on GCP | `evidence/windows-host/` | run live 8 Dec: image baked, eShop MVC built and served under IIS, F2 rung 6 13/13 identical (`live-runs.md`) |

## Tests
- `make verify`: ruff, mypy --strict, 589 unit tests (no Docker, no model).
- `make test-int` (Docker):
  - the .NET 10 sandbox;
  - the Mode B stack: a naive port and an overfitted port are both rejected;
  - delivery: the strangler routes by evidence (a failed port stays on legacy and still
    replays identically), and the data dry run catches lost rows and script errors;
  - optimization: indexes accepted; an equivalent cursor removal keeps parity but is
    rejected as not faster; a rewrite without the quirk is rejected on results;
  - PHPStan sidecar: loose comparison and removed API found, an unparsable PHP 5 file is
    excluded and listed. On 7 Dec (D27): 35 integration tests in all, incl. F1, B2, optimization ladder and summaries.
    On 8 Dec (D28): 71 in all, adding HTTPS + login flows, traced recordings, Rector, Blazor,
    overload tools, embeddings, the feature truth, signed policy and the Windows-host
    forwarder / parity (fake host).

## What does not work yet (stated, not hidden)
- **Windows host (run live 8 Dec, partly):** bake, MSBuild, IIS serve and F2 rung 6 ran on
  eShop MVC (13/13 screens identical, `evidence/windows-host/live-runs.md`). Not run yet:
  vstest on the host, Mode A rung 2 against a legacy baseline, recorded traffic (rung 3).
  No seeded SQL Server on the host, so B2 recording of .NET Framework apps with a database
  stays gated; eShop ran with its own mock-data switch.
- **Gemini:** the key is on Google's free tier, which allows 0 requests to the pinned
  gemini-4-neon; billing must be enabled before any Gemini run. The rung 5 review also needs
  client approval. The spot-checks so far used Claude (same vendor).
- **Mode B:** addresses from getenv or request input, raw sockets, certificate pinning,
  bcrypt / salted password seeding and CSRF tokens in login forms still go to a person.
  Stubbed services answer `{}` unless the called endpoint has its own recording. SQL Server sandbox not built (MariaDB only; mssql image is
  amd64 only). B2 records .NET 8 only; outbound HTTP, mail, session and auth are gated for .NET.
- **Frontend:** F1 pages recorded as an anonymous visitor; Blazor is static SSR only and
  compared with the Razor-views build, not the legacy app; Web Forms always goes to a person.
- **Graph:** one Function node per overload (D28); 926 Orchard calls stay ambiguous (one
  low-confidence edge per candidate). PHP: 28 PHP 4 constructor calls and 46 ambiguous
  method calls are dropped by the resolver (found by tracing). .NET graphs ingested before
  8 Dec keep the old ids until re-ingested.
- **Optimization:** the summary table covers one SQL shape; blobs on a file system, no key
  rotation; signatures have no expiry or revocation list.
- **Evals:** Opus has 3 runs on 16 of 38 cases only; regex checks, no LLM judge; no
  non-Anthropic model has run yet (Gemini billing).
- **Data dry runs:** MySQL / MariaDB only. SQL Server scripts go to a person.
