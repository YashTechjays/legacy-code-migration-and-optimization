# Proposed D28 entry (for the lead to merge into DECISIONS.md)

## D28 · 2026-12-08 · Mode B: HTTPS stubs, addresses from constants, login flows
- **HTTPS stubs** (`lma/modeb/tls.py`, driver in `lma/modeb/stack.py`): per recording and per
  replay a new CA and one certificate per stubbed host, written only into that run's sandbox
  folder; the CA key never leaves memory. The stub serves TLS on 443 of the app's loopback
  (same `--add-host`, still `--network none`), picks the host certificate by SNI, and
  records the scheme with every call. Legacy PHP trusts it via `curl.cainfo` /
  `openssl.cafile`; the Python app via `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE`. Client
  certificates, pinning and own CA bundles stay with a person. A port that switches TLS
  checks off fires a guard.
- **Addresses** (`lma/modeb/outbound.py`): each call site's address expression is evaluated
  from literals, constants, single assignments and wrapper parameters. getenv, request
  input, values assigned two ways and raw sockets stay gated, with the reason.
- **Login flows** (`lma/modeb/login.py`): the login endpoint is the one that writes the
  session key the target reads, takes a password input and checks it with md5 / sha1 /
  sha256 / plain against a named column. Synthetic users (`lma-pass-<row>`) are seeded.
  Bcrypt and salted hashes are named, not guessed. Targets get sequence cases (one cookie
  jar; every step compared); the login endpoint is ported first, pulled in by `--endpoint`.
- Demo: `demo-targets/manifest-account.yaml` (account-web; base demo unchanged). Results,
  cost and negative controls: docs/evidence/modeb-https-login/README.md.

## CLAUDE.md lines that should change
- "Current state", D27 bullet: "Mode B session priming + HTTP stubs + mail capture" ->
  "Mode B session priming, login sequences, HTTP and HTTPS stubs (throwaway CA per run),
  addresses from constants, mail capture (D28)".
- "Not built": drop "HTTPS stubs" and "Mode B login flows beyond session priming"; add
  "bcrypt / salted password seeding, CSRF tokens in login forms, multi-host strangler login".
- Commands: `lma modeb demo-targets/manifest-account.yaml --repo account-web` (login + HTTPS demo).
