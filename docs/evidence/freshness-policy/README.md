# Client sign-off of the per-report freshness policy (ladder steps (d) cache, (e) pre-generation)

Measured in this repo on 2026-12-08. Synthetic data only. No model calls: live spend **$0**.

## What changed

Before: the policy had free-text `approved_by` / `approved_on`. Anyone could type them,
nothing tied them to the policy content, and they were the only gate on cache and
pre-generation.

Now:

- **Signature.** A report is signed off only when its `signoff` block holds an Ed25519
  signature that verifies:
  - under a key registered for the named signer in the workspace manifest
    (`freshness_signers: [{name, public_key}]`, raw 32-byte key in base64);
  - over a canonical form of project, report, `freshness`, `max_staleness_s`, `vary_by`,
    `target_ms`, `async_over_ms`, signer and date (compact JSON, sorted keys, numbers as
    float, `vary_by` as a sorted set; format tag `lma-freshness-policy/1`).
  Change any of these after signing and the approval is void.
- **Free text is informational.** `approved_by` / `approved_on` still load and are shown in
  the report as "informational only, they approve nothing". Old policy files load unchanged
  and count as unsigned (`docs/evidence/optimization/optimization-policy.yaml` and
  `demo-targets/optimization-policy.yaml` both load as `unsigned`).
- **Unsigned behaves as before.** Unsigned, unknown-signer, malformed or bad-signature
  policies: cache and pre-generation are measured on the sandbox, never recommended
  ("awaiting the client's signed sign-off (<state>: <reason>)"). No policy entry: real-time,
  as before. Narrowing `vary_by` without a verified signature is refused at load, as before.
- **The agent never signs.** It has no private key. `lma policy keygen` and `lma policy
  sign` are client-side commands. `keygen` refuses to write a key inside the LMA repo and
  writes the key file with mode 0600. `sign` shows what is approved in plain words and asks
  for the report name before signing. A unit test checks that no module other than
  `lma/optimize/signoff.py` and `lma/cli_policy.py` calls the key or signing functions.

## Commands

```
uv run lma policy draft <target> --report monthly_revenue --report daily_revenue \
  [--policy current.yaml] [--results <workspace>/<project>/optimize] [--out DIR]
# client side, on the client's machine:
uv run lma policy keygen --name "Jane Doe (Finance)" --out ~/keys [--passphrase-env VAR]
uv run lma policy sign <target> --report monthly_revenue --key ~/keys/jane-doe-finance.ed25519.pem \
  --signer "Jane Doe (Finance)" [--policy FILE] [--signed-on YYYY-MM-DD] [--passphrase-env VAR]
# migration team:
uv run lma policy verify <target> [--policy FILE]
uv run lma optimize <target> --report R --ladder --policy FILE   # verifies, never signs
```

`LMA_RUN_TAG=<tag>` (new, optional) puts a tag in the sandbox container and volume names, so
parallel runs on a shared Docker host can be told apart.

## Draft and sign-off sheet

[`freshness-signoff-sheet.md`](freshness-signoff-sheet.md) and
[`freshness-policy-draft.yaml`](freshness-policy-draft.yaml): `lma policy draft demo-targets
--report monthly_revenue --report daily_revenue`, with the signed run's ladder results.

- **From the graph:** where each report lives, the tables it reads (these are the
  invalidation events), and the writers of those tables with file:line.
- **From the ladder results:** legacy time per request, the fastest live step and its write
  cost, cache hit and miss times, pre-generated serve time, and whether the figures change
  with the clock.
- **Four options** with what each means for users: always live, up to 5 minutes, up to 1
  hour, once a day. Plus who may share a saved copy, the target time and the async
  threshold.
- **No choice is made for the client.** The draft keeps the current policy's values
  (monthly_revenue) or the safe default, always live (daily_revenue, which has no ladder run
  yet: the sheet says "not measured yet").
- **The `info` block is for reading only.** It is not signed, and the ladder recomputes it
  from the graph.

## Ladder re-run: signed vs tampered policy

Target: a copy of `demo-targets` as project `pol-demo`. Its manifest registers the synthetic
signer "Example Client QA". The key was made with `lma policy keygen` in a temp folder (key id
`fab110ec435c9ac6`), never committed, and deleted after the runs.

The run was the same as `docs/evidence/optimization/`: `lma optimize --report
monthly_revenue --worker none --candidate docs/evidence/end-to-end/optimize/01-rewrite.sql
--ladder`, 20,000 synthetic orders.

Test policy: `max_staleness` 3600 s, scope tenant+role+user, async above 10 s. The target is
0.25 ms. It was chosen so that only a serving step could meet it, which makes the sign-off
decide the outcome.

| | signed ([policy](policy-signed.yaml), [report](ladder-signed.md), [json](ladder-signed.json)) | tampered after signing: `max_staleness_s` 3600 -> 7200 ([policy](policy-tampered.yaml), [report](ladder-tampered.md), [json](ladder-tampered.json)) |
|---|---|---|
| `lma policy verify` | verified | bad_signature |
| Client sign-off in the report | **verified**, Example Client QA, 2026-12-08, key fab110ec435c9ac6 | **not approved** (bad_signature) |
| (a) rewrite / (b) index / (a)+(b) | accepted, 22.37 / 110 / 12.02 ms: above target, climb | accepted, 20.70 / 105 / 26.82 ms: climb |
| (c) summary table | accepted, 1.16 ms: climb | accepted, 1.01 ms: climb |
| (d) cache | accepted, 0.26 ms hit: **judged on speed**: "0.26 ms > target 0.25 ms: climb" | accepted, 0.23 ms hit: **"awaiting the client's signed sign-off (bad_signature ...)"** |
| (e) pre-generated | accepted, 0.63 ms: judged on speed, climb | accepted, 0.28 ms: **awaiting the signed sign-off** |
| (f) async job | not needed (live 4,372 ms < 10 s) | not needed (live 3,661 ms < 10 s) |
| All results identical to legacy | yes, every step | yes, every step |

What the runs show:

- **Signed:** the signature cleared the sign-off gate, and cache and pre-generation were then
  judged on speed like every other step. On this run the cache hit was 0.26 ms, just above
  the 0.25 ms target, so nothing met the target. This is a measured outcome; it is not
  hidden.
- **Tampered:** the cache hit was 0.23 ms and would have met the target. It was not
  recommended because the policy no longer matched its signature.
- **Machine load:** timings moved between runs (legacy 3.3-6.3 s per request; cache hit
  0.08 ms on 7 Dec and 0.23-0.26 ms today) because other jobs were using the host.

[`recompute-signed-run.json`](recompute-signed-run.json) re-applies `recommend()` to the
signed run's **measured** steps, with no new measurement:

| target | signed | unsigned |
|---|---|---|
| 0.25 ms | cache: "0.26 ms > target: climb" | cache: awaiting signed sign-off |
| 1 ms | cache: **recommended**; pre-generation: not needed | cache: awaiting signed sign-off |

## Negative controls (all rejected)

From [`negative-controls.json`](negative-controls.json) (script run 2026-12-08, keys in a temp
folder) and `tests/unit/test_freshness_signoff.py`:

| case | state | cache recommendation |
|---|---|---|
| control: signed, unchanged | verified | recommended |
| tampered: max_staleness_s 3600 -> 7200 | bad_signature | awaiting signed sign-off |
| tampered: target_ms | bad_signature | awaiting |
| tampered: freshness -> daily | bad_signature | awaiting |
| tampered: vary_by narrowed to tenant | refused at load (PolicyError) | - |
| tampered: signed_on edited | bad_signature | awaiting |
| tampered: one signature bit flipped | bad_signature | awaiting |
| free text only (approved_by / approved_on) | unsigned | awaiting |
| wrong key (registered name, other private key) | bad_signature | awaiting |
| unregistered signer | unknown_signer | awaiting |
| report missing from the policy | no_entry (real-time default) | not allowed: results must be live |
| signed for another report (daily_revenue's signoff on monthly_revenue) | bad_signature | awaiting |
| signed for another project | bad_signature | awaiting |

The unit tests also cover a malformed block (not base64, extra keys, a bare string) and a
signer renamed to another registered signer. Both are rejected.

## Event-based invalidation from the graph

1. **Every report, from the graph** (`lma/optimize/invalidation.py`, runs in every ladder run
   and in `lma policy draft`):
   - The real generated cache module is used, with an in-memory key-value store.
   - Per report and per scope, one entry is filled.
   - Then a write is applied to each table any report reads, plus one table no report reads.
   - Pass: exactly the reports reading the table lose their entries, and every other entry
     stays.
   - Demo (both reports read invoices + orders): ok. The users write drops none; the
     invoices and orders writes drop both reports.
   - Synthetic three-report map (a: orders, b: users, c: invoices+orders): ok, e.g. orders
     drops a and c and keeps b.
2. **Live, through the outbox triggers** (MariaDB + Redis sandbox, both ladder runs):
   - A synthetic control entry, `lma_control_users`, reads only `users`.
   - The users insert dropped 1 entry (the control) and kept 9.
   - The invoices and orders inserts dropped the 9 report entries and kept the control.
   - Served result = live after every write.
   - This closes the earlier limit "two reports, same tables: cannot show A dropped, B kept".
3. **Negative controls:**
   - A cache map that misses `invoices` for one report: rejected (unit and
     `negative-controls.json`).
   - A cache map that adds `orders` to a report: rejected.
   - A report missing from the cache map: rejected.
   - Live (`tests/integration/test_optimization_ladder_stack.py`): the cache was built with
     monthly_revenue missing `invoices`. The invoices write invalidated only daily_revenue,
     and both checks failed: "exactly the reports reading it" and "served result equals live
     after the write" (a stale value was served).

## Tests run

- `make verify`: ruff check, ruff format --check, mypy --strict on 199 files, **441 unit tests
  passed**.
- New: `tests/unit/test_freshness_signoff.py` (23 tests). Updated:
  `tests/unit/test_optimization_ladder.py` (free text no longer approves; a signed policy
  does).
- `LMA_RUN_TAG=pol uv run pytest -m "" tests/integration/test_optimization_ladder_stack.py`:
  **4 passed** (3 existing + the live invalidation negative control) in 80 s.
- Two full `lma optimize --ladder` runs (signed, tampered). No containers or volumes were
  left behind.

## Limits

- **No expiry or revocation list.** A signature has no end date. To revoke a key, remove it
  from the manifest, and every policy it signed falls back to unsigned.
- **Only the client's own key handling protects it.** We cannot verify that the client keeps
  the private key safe. `keygen` offers passphrase encryption (`--passphrase-env`).
- **Project name.** The canonical form binds the manifest's project name. Renaming the
  project voids all signatures, which is intended.
- **Comments are lost on signing.** `lma policy sign` rewrites the policy YAML and drops its
  comments.
- **`info` is not signed.** If the graph later finds a new table for a report, invalidation
  follows the graph, but the signature does not change. A person should re-read the sheet.
- **Sheet wording.** "As soon as the change log is read" depends on the outbox drain
  interval, which is a deployment setting and was not measured here. The sheet's "first
  request after a change" time is the legacy SQL on the sandbox; on top of (a)+(b) it would
  be about the (a)+(b) time.
- **Not checked by a client.** The sheet's plain language has not been reviewed by a real
  client approver.
- **Synthetic numbers.** All timings are sandbox numbers on synthetic data, on a shared,
  loaded host.
