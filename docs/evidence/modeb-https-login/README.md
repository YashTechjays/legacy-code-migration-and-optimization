# Mode B: HTTPS stubs, addresses from constants, login flows (2026-12-08)

B3 PHP -> FastAPI. Until now (D27) three things stayed with a person: HTTPS calls,
addresses built at runtime, and logins beyond a primed session. This closes the parts
that can be checked without guessing, and names the rest.

## What was built

| Piece | File | What it does |
|---|---|---|
| Throwaway TLS | `lma/modeb/tls.py` | Per recording and per replay: a new CA and one RSA-2048 certificate per stubbed host (SAN = host, 2 days), written only to that run's `tls/` folder. The CA key stays in memory and is dropped. Nothing touches the host trust store. |
| TLS stub | `STUBS_PY` in `lma/modeb/stack.py` | One stub server per port; HTTPS on 443 of the app's loopback (same `--add-host`, containers stay `--network none`); the certificate is picked by SNI; the handshake runs in the request thread, so a client that does not trust the CA is recorded as a failed call. Every call records method, **scheme**, host, path, query, body. |
| Trust wiring | `stack.start_php` / `start_python` | Legacy PHP: `-d curl.cainfo=/lma/tls/ca.pem -d openssl.cafile=...`. Python app: `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`. |
| Address resolver | `lma/modeb/outbound.py` | Evaluates each call site's address (`curl_init`, `CURLOPT_URL`, `file_get_contents`/`fopen` on URLs) from literals, constants (also built from other constants), single assignments and wrapper parameters. getenv, request input, a variable assigned two ways, raw sockets: gated with the reason. Client certificates, pinning, own CA bundles: gated. A legacy `CURLOPT_SSL_VERIFYPEER false` is recorded. |
| Login flows | `lma/modeb/login.py`, `spec.py`, `sources/php.py` | Session keys read vs written. A login endpoint = takes a password-like POST input, writes a session key, reads a table with a password-like column the code names, hashes with md5 / sha1 / sha256 / plain. Synthetic users (`username-<row>` / `lma-pass-<row>`) are seeded as the code hashes them. The endpoint that reads the key exactly one login writes gets sequence cases (one cookie jar). Two candidate logins: no pick, a note. bcrypt (`password_verify`) and salted hashes: named, not seeded. |
| Driver + compare | `stack.py`, `compare.py` | A case may carry `steps`; each step is recorded and compared like a case (status, content type, Location, body, session after, DB diff, outbound calls, mail); problems name the step. |
| Run order | `sources/php.py` | Login endpoints are ported first; `--endpoint /payout.php` pulls in its login. |
| New-app helpers | `skeleton/session.py` | `save(request, data, response)` starts a session (sets PHPSESSID) when there is none; `regenerate()` = `session_regenerate_id(true)`. |
| Guards | `run.py` | A port that switches TLS checks off (`verify=False`, `CERT_NONE`, unverified context) while the legacy code keeps them on fires a guard. The hard-coded-response guard no longer fires on a fixed text whose every word is in the legacy source (static error messages, static pages). |
| Prompt | `prompts.py` | modeb-v4: HTTPS checks stay on; `steps` = login flow, every step compared. |
| Demo | `demo-targets/account-web`, `db/accounts.sql`, `manifest-account.yaml`, `EXPECTED-account.md` | `/login.php` (md5 check, `session_regenerate_id`, `failed_logins` counter) and `/payout.php` (needs the login, calls `https://payouts.example.test` through `PAYOUT_URL = 'https://' . PAYOUT_HOST . '/v1'`). Separate manifest: the base demo and its ground truth are unchanged. |

## Results (all measured here, 2026-12-08)

Ingested as project `mbx-demo` (a local copy of `manifest-account.yaml`): 108 nodes, 130
edges. The graph keeps an UNRESOLVED edge for the payout call ("url built at runtime");
the Mode B resolver finds `https://payouts.example.test` from the constants.

| Run | Worker | Endpoint | Status | Cases (hidden) | Cost |
|---|---|---|---|---:|---:|
| live | Claude (claude-opus-5-5) | /login.php | verified, 1 attempt | 15/15 (5) | $0.22 |
| live | Claude (claude-opus-5-5) | /payout.php | verified, 1 attempt | 21/21 (7) | $0.38 |
| no model, existing D27 port | none | /api/invoice | verified | 9/9 | $0 |
| no model, existing D27 port | none | /checkout.php | verified | 11/11 | $0 |

Live spend: **$0.60** (cap $6). Invoice and checkout were re-recorded on the new driver
and replayed against their D27 ports, unchanged (copied into `workspaces/mbx-demo`).

payout's 21 cases: 15 primed-session cases (generic, boundary), another user, no session,
and 4 login sequences: good login, another user, wrong password, unknown user. Legacy facts
the recording shows: the login answers 302 + new session id, a wrong password writes
`failed_logins + 1`, `USERNAME-1` logs in (MySQL collation), the HTTPS call is made with
`account=acct-<uid>&amount=<n>.00`, the stub's `{}` answer gives `queued`, `json_encode(1.0)`
is `1`.

### Negative controls (each must fail; they did)

On the live port, replayed against the live recording (`negative-controls.jsonl`):

| Variant (one-line change of the live port) | Result |
|---|---|
| unchanged | 21/21, no guard |
| skips the HTTPS call (`ref = None`) | **8/21**: every case that pays out fails on "calls to other services" (response and DB alone would have passed) |
| ignores the login check | **18/21**: `no-session`, `login-seq-bad-password`, `login-seq-unknown-user` answer 200 instead of 302 |
| TLS checks off (unverified SSL context) | 21/21 but the guard fires: not verified |

Scripted ports in `tests/integration/test_modeb_login_https.py` (no model): a faithful
port verifies both endpoints; skip-HTTPS, ignore-login and plain-http variants fail;
`verify=False` fires the guard. 5 passed (about 4 min).

## Tests

- Unit: `tests/unit/test_modeb_https_login.py` (15): certificates (CA, SAN, issuer, 2-day
  validity, key mode 0600, fresh CA per run, bad host refused), the TLS stub in-process
  (trusted client, SNI for two hosts on one port, untrusted client fails and is recorded,
  wrong host name fails), address resolution and gating, client cert / pinning / own CA,
  password schemes, demo derivation, login pulled in by `--endpoint`, seeded md5, two
  logins not picked, step-by-step compare, scheme compare (old recordings still match),
  session start / regenerate, contract text and TLS guard.
  `tests/unit/test_modeb_session_stubs.py` updated (HTTPS is no longer gated).
- `make verify`: ruff, ruff format, mypy --strict, 433 unit tests passed.
- Integration (`-m ""`): `test_modeb_login_https.py` (5), `test_modeb_stack.py`,
  `test_delivery_stack.py` (strangler, uses the same stack): 10 passed in 547 s.

## Commands

```
uv run lma analyse demo-targets/manifest-account.yaml                 # ingest (here: as mbx-demo)
uv run lma modeb demo-targets/manifest-account.yaml --repo account-web --no-phpstan
uv run lma modeb demo-targets/manifest-account.yaml --repo account-web --endpoint /payout.php   # pulls in /login.php
uv run pytest -m "" tests/integration/test_modeb_login_https.py
```

## Files here

`run-*.md` (run reports), `account-web-*-evidence.md` (unit evidence), `payout-recording.json`
(the legacy recording incl. steps and HTTPS calls), `live-port-payout.py.txt` (the agent's
port), `negative-controls.jsonl`. Local paths stripped.

## Limits (not done, not verified)

- External services answer the default `{}` (no recording of a provider outside the
  project). The payout's "sent" branch (provider returns an id) is never exercised; a
  port that ignores the provider's answer would pass. Client-supplied sample responses
  would close this.
- Password seeding: md5, sha1, sha256, plain only. bcrypt (`password_verify`), salted or
  peppered hashes, CSRF tokens in the login form, multi-factor, logins in another repo or
  behind a different host: not derived (the endpoint keeps primed-session cases and a note).
- The login step runs on the same app as the target (the login is ported first). Legacy
  login + new target behind the strangler proxy is not exercised here.
- Address resolution reads one level of wrapper parameters and single assignments; config
  arrays (`$config['url']`), class constants and `sprintf` are treated as runtime (gated).
- HTTPS stubs are PHP-side only; .NET (B2) sources still gate outbound calls.
- PHPStan was off (`--no-phpstan`) for these runs, as in the D27 checkout evidence.
- One live run, one model; costs are this run's.
- Pre-existing, not changed: the evidence ladder labels rung 1 "builds on .NET 10" for
  Mode B (it is compile + import of the Python app).
