# core-api: expected facts (ground truth from the code)

Synthetic ASP.NET Core 8 Web API (ours, not client code), project `coreapi`, repo
`orders-api`. Target for B2 (.NET -> FastAPI) in Mode B. MySQL dialect schema in
`db/schema.sql`; the app uses Pomelo EF Core (MariaDB 11.4 server version) and plain
MySqlConnector ADO.NET.

## Runtime

- `OrdersApi.csproj`: `Microsoft.NET.Sdk.Web`, `net8.0` -> resolver rung 1 "exact", pinned
  `mcr.microsoft.com/dotnet/sdk:8.0` (build) + `aspnet:8.0` (run), both by digest in
  `lma/envresolver/catalogue.yaml`.
- Connection string read by the code: `Shop` (`GetConnectionString("Shop")` in Program.cs and
  Services/CustomerStats.cs). Database name in appsettings.json: `shop`. The password in
  appsettings.json is a fake; the build output gets `ConnectionStrings:Shop` replaced.
- Database provider: MySQL / MariaDB only (no SQL Server).

## Endpoints (5)

| Verb + route | Action | Inputs (binding) | Tables read / written | Rule pack areas |
|---|---|---|---|---|
| GET /api/Quote | QuoteController.Get | price, qty, taxRate, discountPct (query) | - | decimal, Math.Round ToEven + AwayFromZero, binding defaults, route case |
| GET /api/orders/{id} | OrdersController.Get | id (route, `{id:int}`) | orders (+ customers, order_lines, products via Include) | EF Include, DateTime, decimal |
| POST /api/orders | OrdersController.Create | req: CreateOrderRequest (body) | reads customers, products; writes orders, order_lines | [ApiController] validation, JSON web defaults, SaveChanges, DateTime.UtcNow |
| GET /api/reports/sales | ReportsController.Sales | from (DateTime), to (DateTime?), culture (query) | orders | LINQ GroupBy, culture formatting (en-US, de-DE, fr-FR), DateTime binding |
| GET /api/customers/{id}/stats | CustomersController.Stats | id (route), includeOpen (query) | customers, orders | ADO.NET SQL, DI (ICustomerStats -> CustomerStats), Math.Round |

Notes on the graph (Roslyn sidecar):
- `[Route("api/[controller]")]` gives `/api/Quote` (controller name case kept); ASP.NET Core
  routing ignores case, so `/api/quote` answers too.
- Interface calls (IPricing, ICustomerStats) are CALLS edges to the interface methods; the
  Mode B spec follows them to the implementing classes (`Pricing`, `CustomerStats`).
- Known gap: EF writes through a navigation collection (`order.Lines.Add(...)` then
  `SaveChanges`) are not WRITES edges: the graph shows POST /api/orders writing `orders`
  only. The Mode B database diff covers every table, so `order_lines` inserts are still
  recorded and compared.

## Behaviour the port must keep (from the code)

- Quote: `unit = Math.Round(price, 2)` (banker's rounding), discount rounded with
  `MidpointRounding.AwayFromZero`, tax with ToEven; decimals keep their scale in the JSON
  (`10`, `2.00`, `0.0`); `note` is `null` unless discountPct > 0; 400 `{"error": ...}` for
  qty <= 0, price < 0 or discountPct > 100; non-numeric query values are 400 ProblemDetails.
- Orders GET: 200 with camelCase OrderDto, `createdAt` without offset; 404 ProblemDetails
  for a missing id; 404 with an empty body for a non-integer id (route constraint).
- Orders POST: data-annotation validation (Required, MinLength(1), Range(1, 1000),
  MaxLength(200)) as 400 ProblemDetails; unknown customer -> 404 `{"error", "customerId"}`;
  unknown sku -> 400; success -> 201, `Location: http://<host>/api/orders/<id>`, line unit
  price = `Math.Round(unit_price * (1 + tax_rate / 100), 2)`, `createdAt` = UTC now with
  `Z`; inserts one `orders` row and one `order_lines` row per line.
- Sales: `[from, to)` (to defaults to from + 30 days), groups ordered by revenue desc then
  status, `share` rounded to 1 decimal (ToEven), labels with `N2` / `C` in the culture, the
  period with the culture's short date; unsupported culture -> 400.
- Customer stats: COUNT / SUM / MAX over the customer's orders (`includeOpen=false` drops
  status `open`), average rounded ToEven to 2 decimals, `memberSince` as `dd MMM yyyy`
  (invariant culture), 404 `{"error", "id"}` when the customer does not exist.

Measured results of a run on this fixture: docs/backend-b2.md and docs/evidence/b2/.
