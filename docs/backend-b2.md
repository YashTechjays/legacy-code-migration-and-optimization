# B2: .NET -> Python (FastAPI) in Mode B

B2 reuses the Mode B core built for B3 (spec, recording on the legacy runtime, agent port
with hidden cases, replay, ladder, guards, evidence). Everything .NET-specific sits behind a
source adapter next to the PHP one; the core has no language code.

```
lma/modeb/sources/
  base.py            SourceAdapter: prepare() -> specs + cases + legacy runtime; path facts
  php.py             B3 (the existing PHP code, unchanged behaviour)
  dotnet.py          B2: endpoints, gating, build, runtime
  dotnet_spec.py     .NET spec from the graph + C# signature / DTO parsing, cases
  dotnet_runtime.py  restore (network) -> publish (offline) -> run (offline)
lma/paths/b2_dotnet_python/rules.yaml   B2 rule pack v2 (case values, guidance, guards)
lma/modeb/skeleton/netcompat.py         helper copied into B2 output repos
```

Run: `lma ingest tests/fixtures/dotnet/core-api` then
`env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma modeb tests/fixtures/dotnet/core-api --repo orders-api`.
The CLI picks the source adapter from the repo's manifest `language` and the prompt
profile (`modeb` or `modeb-b2`).

## Spec per endpoint (deterministic)

- Route and verb: Endpoint nodes from the Roslyn sidecar (attribute and conventional
  routes). The unit name is `VERB /route` (`GET /api/orders/{id}`), so two verbs on one
  route are two units with their own evidence.
- Code the action runs: CALLS edges from the action, with calls to an interface method
  expanded to the classes that implement the interface (how DI resolves `IPricing`).
  Tables read / written: the READS / WRITES edges of that code (EF DbSet use, SQL text).
- Parameters: parsed from the C# signature: type, default, `[From*]` attribute, or the
  `[ApiController]` inference (route template name -> route, simple type -> query,
  interface -> services, complex type -> body).
- JSON body: the `[FromBody]` DTO's properties (class properties or record parameters),
  JSON names (camelCase), validation attributes (Required, Range, MinLength, MaxLength,
  StringLength, ...), nested DTOs and lists.
- Rule pack: each rule's `detect` regex runs over the C# the endpoint executes; matching
  rules' guidance goes into the spec the agent reads.

## Cases

One input changed at a time from a typical request, values from the rule pack per C#
type (`int`, `decimal` with the midpoints 2.675 / 2.665 / 0.125 / -2.5, `bool`,
`DateTime`, strings with seeded values, cultures), plus the numbers the code compares each
input with (`qty <= 0` -> 0 and 1), JSON body variants (each property missing, null, wrong
type, number as a string, Range edges, too long; PascalCase names, unknown property,
malformed JSON, empty body, array) and the route in lower case when the route has capitals
(ASP.NET Core routing ignores case, FastAPI does not). Every third case is hidden from the
agent. The driver sends raw JSON bodies (`Case.json_body`), so malformed JSON is a case too;
PHP cases are unchanged.

## Legacy runtime

| Legacy | What happens |
|---|---|
| .NET Core 3.1 / .NET 5-9 with a pinned catalogue entry (now: .NET 8) | `dotnet restore` in the pinned SDK image (the only step with network; the repo is copied to a scratch folder, the checkout is mounted read-only), `dotnet publish --no-restore` with `--network none`, scratch source deleted, `appsettings*.json` values under `ConnectionStrings` and secret-looking keys replaced by `lma-stand-in`, `web.config` dropped. Run on the pinned aspnet image, `--network none`, on 127.0.0.1:8001 (same port as the port, so absolute `Location` headers compare), `ConnectionStrings__<name>` pointing at the Mode B MariaDB unix socket. Build cached by source hash + SDK image. |
| .NET Framework | spec built, every endpoint `gated: .NET Framework: the legacy runtime needs the Windows host (not set up yet)`. Nothing recorded, nothing marked verified. |
| SQL Server / PostgreSQL / SQLite / Oracle provider | gated: the sandbox database is MariaDB only. |
| HttpClient, SmtpClient, session, `[Authorize]`, `IFormFile`, `[FromForm]`/`[FromHeader]` | the endpoint is gated with the reason (stubs, mail capture and auth priming exist for PHP only). |

Images are pinned by digest in `lma/envresolver/catalogue.yaml`; the resolver now answers
rung 1 "exact" for a `net8.0` project (other .NET Core versions keep the earlier "nearest"
answer and are gated for B2 until a runtime image is added and checked).

## Compare (strict mode for B2)

- JSON numbers are compared as written: a C# decimal keeps its scale (`10`, `2.00`, `0.0`),
  and that text is what a client receives.
- Timestamps within two hours of the request are masked but keep their shape (`T` or space,
  fraction or not, `Z` or offset); timestamps from the seed must be identical.
- W3C trace ids (`traceId` in ProblemDetails) are masked (in every mode).
- Content types `application/*+json` are parsed as JSON.

## Rule pack and prompt

`lma/paths/b2_dotnet_python/rules.yaml` (v2): decimal, Math.Round, System.Text.Json web
defaults, [ApiController] validation and ProblemDetails, DateTime, culture formatting
(ICU characters such as U+202F), LINQ GroupBy, EF Include / SaveChanges, ADO.NET, DI,
async, binding defaults. Guards on the port: `float(` where the C# uses decimal, builtin
`round(` where it uses Math.Round (needs-review, not failed). Guards check the agent's
modules only, not the skeleton helpers. Prompt `modeb-b2-v1` (lma/modeb/prompts.py); client
text reaches the agent only through the Mode B tools (`annotate` + redaction, as for B3).

`app/netcompat.py` in each B2 output repo: `math_round` (ToEven / AwayFromZero, never pads
the scale), `dumps` / `json_response` (Decimal written as its text, .NET DateTime format),
`dotnet_datetime`, `problem` (ProblemDetails). Its unit tests compare with output printed by a
.NET 8 program in this repo (tests/unit/test_b2_netcompat.py).

## Measured results (7 Dec 2026, tests/fixtures/dotnet/core-api)

Live run: worker claude_sdk (claude-opus-5-5), unit budget $1.5, run budget $5.5, rule
pack v1. Legacy build 4.3 s uncached (restore + publish). Evidence: docs/evidence/b2/
(agent-run.md/json, per-endpoint evidence, recordings, the agent's port modules as `port/*.py.txt`).

| Endpoint | Status | Cases passed | Hidden | Attempts | Cost |
|---|---|---:|---:|---:|---:|
| GET /api/customers/{id}/stats | verified | 11/11 | 3 | 1 | $0.32 |
| POST /api/orders | verified | 31/31 | 10 | 1 | $1.41 |
| GET /api/orders/{id} | verified | 7/7 | 2 | 1 | $0.25 |
| GET /api/Quote | verified | 41/41 | 13 | 1 | $0.49 |
| GET /api/reports/sales | verified | 15/15 | 5 | 2 | $1.14 |

Total 105 cases (33 hidden), agent cost $3.62. Rungs 1, 3, 4, 7 passed for every endpoint;
guards clean. Rungs 2, 5, 6 not run (no existing tests in the fixture, no approved second
model, no UI).

What failed on the way: attempt 1 of GET /api/reports/sales failed one hidden de-DE case. The
v1 rule pack told the agent that de-DE / fr-FR put U+00A0 before the euro sign; that was
not measured and is wrong (the recordings show a plain space). The agent followed the
guidance, the hidden case caught it, and attempt 2 matched the recordings. Rule pack v2
corrects it (and states that `COALESCE(SUM(x), 0)` over a DECIMAL(10,2) column reads as
`0.00`). The run above used v1; v2 has not had a live run.

### Negative controls (GET /api/Quote, scripted ports, no model)

From tests/integration/test_modeb_b2_stack.py; numbers in docs/evidence/b2/negative-controls.json.

| Port | Status | Passed | Hidden failed | Guards |
|---|---|---:|---:|---|
| Faithful (Decimal, netcompat.math_round) | verified | 41/41 | 0 | none |
| Naive: `float` + builtin `round()` | failed | 11/41 | 8 of 13 | decimal, math-round |
| Decimal with ROUND_HALF_UP everywhere | failed | 37/41 | 0 | none |

The float port gets 2.67 for price 2.675 (.NET: 2.68) and writes `10.0` where .NET writes
`10`. The half-up port only differs on the banker's midpoint: price 2.665 gives 2.67, .NET
gives 2.66 (cases c03, c04, c18, c19). Guards alone would not catch it; the recorded
midpoint cases do.

## Limits

- .NET Framework: spec only, gated until the Windows host exists (D25: cloud VM, account open).
- SQL Server: gated. `mcr.microsoft.com/mssql/server:2022-latest` publishes an amd64 image
  only (manifest checked here); azure-sql-edge (arm64) is retired. MariaDB only for now.
- Only .NET 8 is pinned in the catalogue; other .NET Core / 5-9 versions are gated until a
  runtime image is added and checked.
- Outbound HTTP, mail, session, `[Authorize]`, forms and file uploads are gated for .NET
  (the stubs, mail capture and auth priming exist for PHP only).
- Graph gap: EF writes through navigation collections are not WRITES edges (see the
  fixture's EXPECTED.md); the database diff still covers every table.
- One fixture, written by us. No client .NET Core code has been through B2 yet.
