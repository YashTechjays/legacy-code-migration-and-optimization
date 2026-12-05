-- lma optimization candidate `index` for report monthly_revenue (index).
-- REVIEWED MIGRATION SCRIPT: benchmarked on a sandbox copy only (synthetic data, 20000 orders, NOW() frozen at 2026-11-30 12:00:00). Results identical for 5 probes; 50.0x faster in the sandbox.
-- Never applied to a client database by the agent: a person applies it.

CREATE INDEX ix_invoices_order_id_status ON invoices (order_id, status);
CREATE INDEX ix_orders_created_at ON orders (created_at);
