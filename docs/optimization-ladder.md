# Optimization ladder: steps (c) to (f)

`lma optimize` already ran ladder steps (a) rewrite and (b) index. With `--ladder` it also
runs the rest of the CLAUDE.md "Optimization track". Each step is a candidate checked on a
sandbox, on the same bar as (a) and (b):

- the results are identical to the legacy SQL;
- the time is measured before and after.

Nothing is applied to a client database. The output is reviewed SQL scripts, generated
code and a recommendation. The ladder runs only after the existing parity gate passes
(the report's entry code is migrated and verified).

Numbers below were measured in this repo on 2026-12-07, on synthetic data only.
Full report: [README](evidence/optimization/README.md),
[json](evidence/optimization/optimization.json).

## Run it

```
make opt-image        # once, needs network: lma-python-opt:3.12 (redis-py + cryptography)
uv run lma optimize demo-targets --report monthly_revenue --worker none \
  --candidate docs/evidence/end-to-end/optimize/01-rewrite.sql --ladder
```

- `--policy FILE` sets the freshness policy. The default is
  `<target>/optimization-policy.yaml`.
- With no policy, the report is treated as real-time, so nothing is served from a cache
  or a blob.
- `--worker none --candidate ...` reuses the rewrite recorded on 2026-12-06, so this run
  had no model calls and cost $0.

## The steps, cheapest safe step first

| Step | What lma produces | How it is checked |
|---|---|---|
| (c) Summary table | SQL script: summary table, refresh procedures, triggers, the view and procedure rewritten over it | Results identical; then 15 writes, then results identical again on the same data; the trigger cost per write is measured |
| (d) Result cache | `report_cache.py` (Redis) and an outbox script (change-log triggers) | Hit result identical; miss and hit latency; scope isolation; exact invalidation; values encrypted |
| (e) Pre-generated blobs | the same module (`BlobStore`) | Served result identical; serve latency; encryption, tamper and scope checks |
| (f) Async job | the same module (`ReportJobs`) | Job result identical; time to answer and time to result; job visible only to its scope |

### (c) Summary table

The summary table is generated deterministically from the legacy SQL (sqlglot plus a few
patterns); no model writes it.

- **Supported shape:** a view grouped by one `DATE_FORMAT` month or day bucket, with a
  rolling `NOW()` window, plus a procedure that runs a cursor over that view. Anything else
  is reported as "not covered", never guessed.
- **One row per bucket.** It holds the aggregates and the per-bucket subqueries, including
  the procedure's per-row `COUNT(DISTINCT user_id)`.
- **Triggers on `orders` and `invoices`** recompute exactly the buckets a write touches:
  - for invoices, through the join key;
  - the refresh uses range predicates, so the accepted index (b) is a prerequisite and is
    included in the script.
- **The summary is never stale**, so this step needs no freshness sign-off.
- **The rolling 24-month window is handled exactly.** Buckets that start inside the window
  are read from the summary. The one month the window cuts is aggregated live, so results
  match the legacy view at any clock time, not only at the frozen sandbox clock.

### (d) Result cache

- **Key:** an HMAC of report, params, tenant, role, user, as-of and a per-report
  generation number. Redis key names contain no report name, tenant or user.
- **Value:** AES-256-GCM, with the same tuple as associated data. A value copied under
  another scope's key fails authentication and is dropped, never served.
- **Invalidation:** a write to table T bumps the generation of exactly the reports that
  read T. The table-to-report map follows the graph from each Report node over
  DEPENDS_ON / CALLS / READS.
  - Writes are detected by outbox triggers, so every writer is covered, legacy PHP
    included.
  - The writers to hook in the app are listed from the WRITES edges:
    `shop-web/checkout.php:L12` and `billing-api/api/invoice.php:L9`.
- **Write during a computation:** a result computed while a write lands is not stored.

### Freshness policy

[`demo-targets/optimization-policy.yaml`](../demo-targets/optimization-policy.yaml) holds,
per report:

- `freshness`: `real_time`, `max_staleness` or `daily`;
- `vary_by`: the cache scope;
- `target_ms` and `async_over_ms`;
- `signoff`: the client's Ed25519 signature (added 2026-12-08, see
  [freshness-policy evidence](evidence/freshness-policy/README.md)).

Rules:

- A report is signed off only when its `signoff` signature verifies against a signer
  registered in the manifest (`freshness_signers`) over exactly the policy in use. Until
  then cache and pre-generation are measured but marked "awaiting the client's signed
  sign-off". The agent has no private key and never signs.
- `approved_by` and `approved_on` are free text: informational only, they approve nothing.
- Narrowing `vary_by` below tenant + role + user is refused without a verified signature.
- `lma policy draft` writes a draft and a plain-language sign-off sheet; `lma policy
  keygen` / `lma policy sign` run on the client side; `lma policy verify` shows the state.
- The demo values are examples and are unsigned.

### Time-dependent SQL

Clock reads are found with their line numbers. The demo has `NOW()` at
`reports/sql/v_monthly_revenue.sql:L15`.

- **Pinned clock.** Every cached, pre-generated or async result is computed with the
  session clock pinned (`SET timestamp = as_of`). `as_of` is the start of the policy's
  staleness bucket and is part of the key and the payload. Parity is checked against the
  legacy SQL at the same instant.
- **Clocks that cannot be pinned** (`SYSDATE()`, SQL Server `GETDATE()`) are flagged as
  blocking for the serving steps.
- **Drift is measured, not assumed.** Each request was rerun with the clock moved +1 day
  and +31 days, with no data change:
  - `sp_monthly_revenue_report(2024)` changed both times (the rolling window drops 2024
    orders);
  - 2025, 2026 and 1999 did not change.
- **So closed years are not immutable for this report**, and a pre-generated blob is
  valid only for its as-of bucket.

## Measured results (demo, monthly revenue report)

**Sandbox:** MariaDB 11.4, offline. 20,000 synthetic orders, `NOW()` frozen at
2026-11-30 12:00:00. Redis 7 over a unix socket.

**Timing method:**
- Per request = the median over the procedure probes (years 2026, 2025, 2024, 1999).
- (a) to (c) used 3 timed runs after a warm-up. The cache used 50 hits and 3 misses per
  request.
- Each step ran on its own fresh sandbox. The legacy time per request varied between
  sandboxes from 1,893 to 3,875 ms, so compare each row with its own legacy column.

| Step | Result | Identical | Legacy ms / request | After ms / request | Speed-up | Recommendation |
|---|---|---|---:|---:|---:|---|
| (a) rewrite | accepted | yes | 3,875 | 12.6 | 389x | **recommended** (cheapest step meeting the 1,000 ms example target) |
| (b) index | accepted | yes | 2,686 | 137 | 32x | not needed |
| (a)+(b) | accepted | yes | 3,730 | 8.5 | 442x | not needed |
| (c) summary table | accepted | yes, also after 15 writes | 2,567 | 0.47 | 6,648x | not needed |
| (d) cache | accepted | yes | 1,893 | 0.08 hit / 2,042 miss | 26,502x at hit | awaiting sign-off |
| (e) pre-generated blob | accepted | yes | 1,893 | 0.08 serve | 23,549x | not allowed: 300 s staleness is too short for scheduled generation |
| (f) async job | accepted | yes | 1,893 | 0.14 to answer / 2,155 to result | n/a: database time does not drop | not needed (requests take < 10 s) |

### What each check showed

**(c) Incremental refresh.**
- 15 writes of the kinds the graph's writers do, plus edge cases:
  - insert now, a backdated insert, inserts on both sides of the window cutoff;
  - move an order between months, update an amount, delete;
  - an orphan invoice, then its order; move an invoice to another order; a status change;
  - an unrelated `users` insert.
- These writes changed the results of 2024, 2025, 2026 and the view.
- After the writes, the candidate was identical to the legacy SQL on the same data.
- **Cost of the triggers:** a median of 5.25 ms per write statement, against 0.63 ms
  without them (about 8x slower writes in the sandbox).

**(c) Negative control.** We took the same script and dropped the three invoice triggers
([json](evidence/optimization/negative-control-summary-no-invoice-triggers.json)).
- Right after the build, results were identical for all 5 probes.
- After the writes it was **rejected**: 2025-04 paid amount 28,589.87, against 28,650.02
  from the legacy SQL.

**(d) Cache.** All 15 checks passed.
- Other tenant, other role and other user all miss A's entry.
- A's value copied under B's key is refused (1 rejection, counted).
- A request without a tenant is refused.
- No names appear in Redis keys.
- No result text appears in the stored bytes.
- A different key cannot decrypt a value.
- Invalidation (9 cached entries):

| Write | Reports invalidated | Entries dropped / kept | Served = live after the write |
|---|---|---|---|
| insert into `users` | none | 0 / 9 | yes |
| insert into `invoices` | daily_revenue, monthly_revenue | 9 / 0 | yes |
| insert into `orders` | daily_revenue, monthly_revenue | 9 / 0 | yes |

**(e) Blobs.** All 6 checks passed:
- no result text in the blob bytes;
- opaque blob names;
- a different key fails;
- a blob copied to another tenant's name fails;
- a flipped byte is refused;
- the next as-of bucket does not find the blob.

**(f) Async job.** Another tenant gets `unknown` for A's job.

## Limits (stated, not hidden)

- **(c) covers one SQL shape only:** a time-bucket view with a `NOW()` window, plus a
  cursor procedure over it, on MySQL / MariaDB. Views without a window, other bucket
  formats and SQL Server indexed views are reported as not covered.
- **The trigger write cost is real.** It was 8x per statement in the sandbox, and bulk
  loads would fire one recompute per row. It must be measured on staging before anyone
  applies the script.
- **Two reports, same tables.** Both demo reports read the same two tables, so the live
  reports cannot show "report A invalidated, report B kept". Since 2026-12-08 the live run
  adds a synthetic control entry that reads only `users`, which shows that case. The graph
  check covers every report. See [freshness-policy](evidence/freshness-policy/README.md).
- **Blob store stand-in.** Blobs are stored on a file system in place of S3 / Azure Blob
  (the same opaque put / get).
- **Keys.** Keys are random per run. In production they come from the key vault
  (`LMA_REPORT_KEY`). There is no key rotation yet.
- **Where the cache miss is measured.** The cache, blob and job steps were measured over
  the legacy SQL objects, so the miss time is the slow legacy query. On top of (a)+(b), a
  miss would cost about the (a)+(b) time.
- **Request parameters.** Requests are the procedure probes, with year parameters only,
  as in (a)/(b).
- **One scheduled measurement.** Pre-generation was timed once per request at one as-of
  time; no schedule ran.
- **Async worker.** The worker is a thread in the driver. Notify is a callback hook, not a
  real channel.
- **Trust in the numbers.** These are sandbox numbers on synthetic data, not a production
  benchmark.

## Files

- Code: `lma/optimize/{ladder,summary,serving,policy,timedep}.py`,
  `lma/optimize/runtime/report_cache.py` (standalone; copied into the output as generated
  code).
- Sandbox image: `infra/sidecars/optimize/Dockerfile`, built with `make opt-image`.
- Tests: `tests/unit/test_optimization_ladder.py` (14 tests) and
  `tests/integration/test_optimization_ladder_stack.py` (3 tests, including the negative
  control).
- Evidence: `docs/evidence/optimization/`. It holds the README, the JSON, the (c) script,
  the outbox script, the negative control and the policy used.
