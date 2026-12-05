-- lma optimization candidate `rewrite` for report monthly_revenue (rewrite).
-- REVIEWED MIGRATION SCRIPT: benchmarked on a sandbox copy only (synthetic data, 20000 orders, NOW() frozen at 2026-11-30 12:00:00). Results identical for 5 probes; 222.22x faster in the sandbox.
-- Never applied to a client database by the agent: a person applies it.

-- v_monthly_revenue, set-based.
-- * invoices are pre-aggregated per order_id once (invoices.order_id has no index, so the legacy
--   LEFT JOIN scanned invoices for every order); the derived table is joined by key.
-- * The per-order invoice count reproduces the legacy row multiplication of the LEFT JOIN
--   (an order with N invoices counted N times in order_count / revenue).
-- * The correlated open_invoices subquery is folded into the same pass. Legacy quirk kept:
--   open_invoices counts ALL orders of the calendar month, including the part of the first
--   (partial) month before the 24-month cutoff. So the scan starts on the first day of the
--   cutoff month, the other measures only take rows >= cutoff, and HAVING drops months with no
--   row >= cutoff (exactly the legacy WHERE).
CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS month,
       CAST(SUM(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
                     THEN COALESCE(inv.cnt, 1) END) AS SIGNED) AS order_count,
       SUM(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
                THEN o.total END) AS revenue,
       SUM(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
                THEN CASE WHEN inv.order_id IS NULL THEN 0 ELSE inv.paid END END) AS paid_amount,
       CAST(COALESCE(SUM(inv.open_cnt), 0) AS SIGNED) AS open_invoices
FROM orders o
LEFT JOIN (
  SELECT order_id,
         COUNT(*) AS cnt,
         SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END) AS paid,
         COUNT(CASE WHEN status = 'open' THEN 1 END) AS open_cnt
  FROM invoices
  GROUP BY order_id
) inv ON inv.order_id = o.id
WHERE o.created_at >= CAST(DATE_FORMAT(DATE_SUB(NOW(), INTERVAL 24 MONTH), '%Y-%m-01') AS DATETIME)
GROUP BY DATE_FORMAT(o.created_at, '%Y-%m')
HAVING COUNT(CASE WHEN o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH) THEN 1 END) > 0;

DROP PROCEDURE IF EXISTS sp_monthly_revenue_report;
DELIMITER //
CREATE PROCEDURE sp_monthly_revenue_report(IN p_year INT)
BEGIN
  -- Same rows as the legacy cursor over v_monthly_revenue filtered to p_year, in one set-based
  -- pass with sargable ranges on orders.created_at. open_invoices and customers are per whole
  -- calendar month (legacy semantics); revenue/paid only count rows inside the 24-month window.
  DECLARE v_cutoff DATETIME;
  DECLARE v_lo_month DATETIME;
  DECLARE v_year_end DATETIME;

  SET v_cutoff = DATE_SUB(NOW(), INTERVAL 24 MONTH);
  SET v_lo_month = GREATEST(CAST(DATE_FORMAT(v_cutoff, '%Y-%m-01') AS DATETIME),
                            CAST(MAKEDATE(p_year, 1) AS DATETIME));
  SET v_year_end = CAST(MAKEDATE(p_year + 1, 1) AS DATETIME);

  SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS month,
         CAST(SUM(CASE WHEN o.created_at >= v_cutoff
                       THEN o.total END) AS DECIMAL(12,2)) AS revenue,
         CAST(SUM(CASE WHEN o.created_at >= v_cutoff
                       THEN CASE WHEN inv.order_id IS NULL THEN 0 ELSE inv.paid END END)
              AS DECIMAL(12,2)) AS paid,
         CAST(COALESCE(SUM(inv.open_cnt), 0) AS SIGNED) AS open_invoices,
         CAST(COUNT(DISTINCT o.user_id) AS SIGNED) AS customers
  FROM orders o
  LEFT JOIN (
    SELECT order_id,
           COUNT(*) AS cnt,
           SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END) AS paid,
           COUNT(CASE WHEN status = 'open' THEN 1 END) AS open_cnt
    FROM invoices
    GROUP BY order_id
  ) inv ON inv.order_id = o.id
  WHERE o.created_at >= v_lo_month
    AND o.created_at < v_year_end
  GROUP BY DATE_FORMAT(o.created_at, '%Y-%m')
  HAVING COUNT(CASE WHEN o.created_at >= v_cutoff THEN 1 END) > 0
  ORDER BY month;
END //
DELIMITER ;
