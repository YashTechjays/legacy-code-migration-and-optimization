# Expected answers: account-web (manifest-account.yaml)

Synthetic code written by us for Mode B (login flows and HTTPS stubs). It is a separate
manifest so the base demo (`manifest.yaml`), its EXPECTED.md, the golden set and the Week 3
evals do not change. account-web uses the demo's `shop` database plus the two tables in
`db/accounts.sql`. Line numbers are 1-based.

## Endpoints

| endpoint | what it does | evidence |
|---|---|---|
| `ANY /login.php` | POST: looks the user up by `username`, compares `md5(password)` with `password_md5`; on success regenerates the session id, sets `$_SESSION['user_id']`, resets `failed_logins`, 302 to `payout.php`; on failure adds 1 to `failed_logins` (known user) and answers 401 `Invalid user name or password`. GET: the sign-in form. | account-web/login.php:6-25 |
| `ANY /payout.php` | Needs `$_SESSION['user_id']` (else 302 to `login.php`). POST `amount` (rounded to 2 places, must be > 0 and <= 500, else 400 JSON). Calls the payout provider over HTTPS, inserts a `payouts` row (`sent` with the provider's id, `queued` without one), answers JSON `{payout_id, status, amount}`. GET: `{"error":"use POST"}`. | account-web/payout.php:7-28 |

## Login flow (what Mode B must derive)

- Login endpoint: `/login.php` writes the session key `user_id` (login.php:14), takes the
  POST inputs `username` and `password` (login.php:8-9), reads `user_logins`
  (login.php:10) and hashes the password with unsalted `md5` (login.php:12).
- Credential table and columns: `user_logins.username` / `user_logins.password_md5`
  (db/accounts.sql:3). `failed_logins` also matches "login" by name; the column with the
  input's own name (`username`) wins.
- `/payout.php` reads `$_SESSION['user_id']` (payout.php:7): exactly one login endpoint
  writes it, so its cases include login sequences (log in, then the payout request, one
  cookie jar), plus the primed-session and no-session cases.
- Legacy quirks a port must keep: the user name compare is case-insensitive (MySQL
  collation), a failed login for a known user writes `failed_logins + 1`, the session id
  changes on login (`session_regenerate_id(true)`), `json_encode` writes `1.0` as `1`.

## HTTPS call (what Mode B must stub)

- `payout_api()` calls `curl_init(PAYOUT_URL . $path)` (lib/payouts.php:4).
  `PAYOUT_URL` is built from constants: `'https://' . PAYOUT_HOST . '/v1'`
  (config.php:5-6), so the base `https://payouts.example.test` is known without running
  the code. The graph keeps an UNRESOLVED edge for this call ("url built at runtime"):
  the PHP adapter does not evaluate constant concatenation; Mode B's address resolver does.
- Certificate checks stay on (no `CURLOPT_SSL_VERIFYPEER`, no own CA bundle, no client
  certificate, no pinning), so a throwaway CA trusted inside the sandbox stands in.
- The provider is outside the project: no recording answers for it, so the stub answers
  the default `{}` and the legacy code stores `queued` with no provider reference.

## Fake secrets

`DB_PASS` (account-web/config.php:4) must be redacted before any model call.
