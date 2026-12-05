-- lma optimization candidate `combined` for report monthly_revenue (rewrite+index).
-- REVIEWED MIGRATION SCRIPT: benchmarked on a sandbox copy only (synthetic data, 20000 orders, NOW() frozen at 2026-11-30 12:00:00). Results identical for 5 probes; 302.21x faster in the sandbox.
-- Never applied to a client database by the agent: a person applies it.

-- v_monthly_revenue: one pass over orders (+ invoices) instead of a correlated subquery per month.
-- Rows are read from the first day of the window's first month so open_invoices can still count the
-- whole calendar month (legacy behaviour); the other measures only count rows inside the 24-month window.
CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS month,
       COUNT(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH) THEN 1 END) AS order_count,
       SUM(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH) THEN o.total END) AS revenue,
       SUM(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
                THEN CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END END) AS paid_amount,
       COUNT(CASE WHEN i.status = 'open' THEN 1 END) AS open_invoices
FROM orders o
LEFT JOIN (SELECT DISTINCT id, order_id, status, amount FROM invoices) i  -- materialized + auto-keyed on order_id
       ON i.order_id = o.id
WHERE o.created_at >= CAST(DATE_FORMAT(DATE_SUB(NOW(), INTERVAL 24 MONTH), '%Y-%m-01') AS DATETIME)
GROUP BY DATE_FORMAT(o.created_at, '%Y-%m')
HAVING COUNT(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH) THEN 1 END) > 0;

DROP PROCEDURE IF EXISTS sp_monthly_revenue_report;
DELIMITER //
CREATE PROCEDURE sp_monthly_revenue_report(IN p_year INT)
BEGIN
  DECLARE v_cut DATETIME;       -- legacy view window start (NOW() - 24 months)
  DECLARE v_cut_month DATETIME; -- first day of the window's first month
  DECLARE v_ys DATETIME;        -- start of p_year
  DECLARE v_ye DATETIME;        -- start of p_year + 1
  DECLARE v_lo DATETIME;        -- first day read for per-month counts

  SET v_cut = DATE_SUB(NOW(), INTERVAL 24 MONTH);
  SET v_cut_month = CAST(DATE_FORMAT(v_cut, '%Y-%m-01') AS DATETIME);
  SET v_ys = CAST(MAKEDATE(p_year, 1) AS DATETIME);
  SET v_ye = v_ys + INTERVAL 1 YEAR;
  SET v_lo = IF(v_cut_month > v_ys, v_cut_month, v_ys);

  SELECT CAST(t.month AS CHAR(7))           AS month,
         CAST(t.revenue AS DECIMAL(12,2))   AS revenue,
         CAST(t.paid AS DECIMAL(12,2))      AS paid,
         t.open_invoices                    AS open_invoices,
         t.customers                        AS customers
  FROM (
    SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS month,
           COUNT(CASE WHEN o.created_at >= v_cut THEN 1 END) AS in_window,
           SUM(CASE WHEN o.created_at >= v_cut THEN o.total END) AS revenue,
           SUM(CASE WHEN o.created_at >= v_cut
                    THEN CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END END) AS paid,
           COUNT(CASE WHEN i.status = 'open' THEN 1 END) AS open_invoices,
           COUNT(DISTINCT o.user_id) AS customers
    FROM orders o
    LEFT JOIN (SELECT DISTINCT id, order_id, status, amount FROM invoices) i
           ON i.order_id = o.id
    WHERE o.created_at >= v_lo AND o.created_at < v_ye
    GROUP BY DATE_FORMAT(o.created_at, '%Y-%m')
  ) t
  WHERE t.in_window > 0
  ORDER BY t.month;
END //
DELIMITER ;

CREATE INDEX ix_invoices_order_id_status ON invoices (order_id, status);
CREATE INDEX ix_orders_created_at ON orders (created_at);
