# Optimization: report monthly_revenue (demo)

Parity gate: passed: reports/web/monthly_revenue.php verified (reports-monthly-revenue-php.json).

Sandbox: MariaDB 11.4 in Docker, offline; synthetic data (20000 orders, 500 users, 30 months); NOW() frozen at 2026-11-30 12:00:00. Probes: sp_monthly_revenue_report(2026), sp_monthly_revenue_report(2025), sp_monthly_revenue_report(2024), sp_monthly_revenue_report(1999), v_monthly_revenue. Agent cost $0.32.

| candidate | source | ladder step | result | speed-up | legacy ms | candidate ms | why |
|---|---|---|---|---:|---:|---:|---|
| Set-based rewrite of sp_monthly_revenue_report, v_monthly_revenue | agent | rewrite | **accepted** | 277.02x | 10435.3 | 37.7 |  |
| Indexes for the join and date-range columns | analysis | index | **accepted** | 50.0x | 10993.4 | 219.9 |  |
| Set-based rewrite of sp_monthly_revenue_report, v_monthly_revenue + indexes | agent | rewrite+index | **accepted** | 302.21x | 10489.8 | 34.7 |  |

Reviewed scripts (a person applies them; never the agent):

- `workspaces/demo/optimize/monthly_revenue/01-rewrite.sql`
- `workspaces/demo/optimize/monthly_revenue/02-index.sql`
- `workspaces/demo/optimize/monthly_revenue/03-combined.sql`

Not executed (recommendations only):

- materialized_view: Summary table per month with incremental refresh
- cache: Redis result cache keyed by report + params + user/role/tenant
- pre_generate: Pre-generate closed periods to blob storage (CSV/Parquet/PDF)
- async_job: Run the remaining live part as an async job with progress + notify
