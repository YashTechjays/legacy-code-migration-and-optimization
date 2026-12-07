-- lma ladder step (c) for report monthly_revenue: summary table + refresh triggers.
-- ACCEPTED on the sandbox (20000 synthetic orders, NOW() frozen): results identical, also after 15 writes; 6648.04x.
-- REVIEWED MIGRATION SCRIPT: a person applies it, never the agent. It adds
-- triggers: measure the write cost on staging before production.

-- (c) summary table for v_monthly_revenue: one row per month bucket, recomputed by
-- triggers for exactly the buckets a write touches. Never stale.
-- prerequisite: the accepted index candidate (refresh = range scans)
CREATE INDEX ix_invoices_order_id_status ON invoices (order_id, status);
CREATE INDEX ix_orders_created_at ON orders (created_at);
DROP TABLE IF EXISTS lma_sum_v_monthly_revenue;
CREATE TABLE lma_sum_v_monthly_revenue AS
SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS lma_bucket,
         COUNT(*) AS order_count,
         SUM(o.total) AS revenue,
         SUM(CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END) AS paid_amount,
         (SELECT COUNT(*) FROM invoices AS i2 JOIN orders AS o2 ON o2.id = i2.order_id WHERE i2.status = 'open' AND (o2.created_at >= NULL AND o2.created_at < NULL)) AS open_invoices,
         (SELECT COUNT(DISTINCT user_id) FROM orders WHERE (created_at >= NULL AND created_at < NULL)) AS x_customers
  FROM orders AS o LEFT JOIN invoices AS i ON i.order_id = o.id
  WHERE o.created_at >= NULL AND o.created_at < NULL
  AND 1 = 0 GROUP BY DATE_FORMAT(o.created_at, '%Y-%m');
ALTER TABLE lma_sum_v_monthly_revenue ADD PRIMARY KEY (lma_bucket);
DROP PROCEDURE IF EXISTS lma_refresh_v_monthly_revenue;
DELIMITER //
CREATE PROCEDURE lma_refresh_v_monthly_revenue(IN p_bucket VARCHAR(10))
BEGIN
  DECLARE lma_lo DATETIME;
  DECLARE lma_hi DATETIME;
  IF p_bucket IS NOT NULL THEN
    SET lma_lo = CAST(CONCAT(p_bucket, '-01') AS DATETIME);
    SET lma_hi = lma_lo + INTERVAL 1 MONTH;
    DELETE FROM lma_sum_v_monthly_revenue WHERE lma_bucket = p_bucket;
    INSERT INTO lma_sum_v_monthly_revenue (lma_bucket, order_count, revenue, paid_amount, open_invoices, x_customers)
  SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS lma_bucket,
         COUNT(*) AS order_count,
         SUM(o.total) AS revenue,
         SUM(CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END) AS paid_amount,
         (SELECT COUNT(*) FROM invoices AS i2 JOIN orders AS o2 ON o2.id = i2.order_id WHERE i2.status = 'open' AND (o2.created_at >= lma_lo AND o2.created_at < lma_hi)) AS open_invoices,
         (SELECT COUNT(DISTINCT user_id) FROM orders WHERE (created_at >= lma_lo AND created_at < lma_hi)) AS x_customers
  FROM orders AS o LEFT JOIN invoices AS i ON i.order_id = o.id
  WHERE o.created_at >= lma_lo AND o.created_at < lma_hi
  GROUP BY DATE_FORMAT(o.created_at, '%Y-%m');
  END IF;
END //
DELIMITER ;
DROP PROCEDURE IF EXISTS lma_refresh_v_monthly_revenue_by_invoices;
DELIMITER //
CREATE PROCEDURE lma_refresh_v_monthly_revenue_by_invoices(IN p_key INT)
BEGIN
  DECLARE done INT DEFAULT 0;
  DECLARE b VARCHAR(10);
  DECLARE cur CURSOR FOR SELECT DISTINCT DATE_FORMAT(created_at, '%Y-%m') FROM orders WHERE id = p_key AND created_at IS NOT NULL;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;
  IF p_key IS NOT NULL THEN
    OPEN cur;
    l: LOOP
      FETCH cur INTO b;
      IF done THEN LEAVE l; END IF;
      CALL lma_refresh_v_monthly_revenue(b);
    END LOOP;
    CLOSE cur;
  END IF;
END //
DELIMITER ;
DROP PROCEDURE IF EXISTS lma_fill_v_monthly_revenue;
DELIMITER //
CREATE PROCEDURE lma_fill_v_monthly_revenue()
BEGIN
  DECLARE done INT DEFAULT 0;
  DECLARE b VARCHAR(10);
  DECLARE cur CURSOR FOR SELECT DISTINCT DATE_FORMAT(created_at, '%Y-%m') FROM orders WHERE created_at IS NOT NULL;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;
  OPEN cur;
  l: LOOP
    FETCH cur INTO b;
    IF done THEN LEAVE l; END IF;
    CALL lma_refresh_v_monthly_revenue(b);
  END LOOP;
  CLOSE cur;
END //
DELIMITER ;
CALL lma_fill_v_monthly_revenue();
DROP TRIGGER IF EXISTS lma_sum_v_monthly_revenue_orders_ai;
DROP TRIGGER IF EXISTS lma_sum_v_monthly_revenue_orders_au;
DROP TRIGGER IF EXISTS lma_sum_v_monthly_revenue_orders_ad;
CREATE TRIGGER lma_sum_v_monthly_revenue_orders_ai AFTER INSERT ON orders FOR EACH ROW CALL lma_refresh_v_monthly_revenue(DATE_FORMAT(NEW.created_at, '%Y-%m'));
CREATE TRIGGER lma_sum_v_monthly_revenue_orders_ad AFTER DELETE ON orders FOR EACH ROW CALL lma_refresh_v_monthly_revenue(DATE_FORMAT(OLD.created_at, '%Y-%m'));
DELIMITER //
CREATE TRIGGER lma_sum_v_monthly_revenue_orders_au AFTER UPDATE ON orders FOR EACH ROW
BEGIN
  CALL lma_refresh_v_monthly_revenue(DATE_FORMAT(OLD.created_at, '%Y-%m'));
  IF NOT (DATE_FORMAT(NEW.created_at, '%Y-%m') <=> DATE_FORMAT(OLD.created_at, '%Y-%m')) THEN CALL lma_refresh_v_monthly_revenue(DATE_FORMAT(NEW.created_at, '%Y-%m')); END IF;
END //
DELIMITER ;
DROP TRIGGER IF EXISTS lma_sum_v_monthly_revenue_invoices_ai;
DROP TRIGGER IF EXISTS lma_sum_v_monthly_revenue_invoices_au;
DROP TRIGGER IF EXISTS lma_sum_v_monthly_revenue_invoices_ad;
CREATE TRIGGER lma_sum_v_monthly_revenue_invoices_ai AFTER INSERT ON invoices FOR EACH ROW CALL lma_refresh_v_monthly_revenue_by_invoices(NEW.order_id);
CREATE TRIGGER lma_sum_v_monthly_revenue_invoices_ad AFTER DELETE ON invoices FOR EACH ROW CALL lma_refresh_v_monthly_revenue_by_invoices(OLD.order_id);
DELIMITER //
CREATE TRIGGER lma_sum_v_monthly_revenue_invoices_au AFTER UPDATE ON invoices FOR EACH ROW
BEGIN
  CALL lma_refresh_v_monthly_revenue_by_invoices(OLD.order_id);
  IF NOT (NEW.order_id <=> OLD.order_id) THEN CALL lma_refresh_v_monthly_revenue_by_invoices(NEW.order_id); END IF;
END //
DELIMITER ;
-- buckets that start inside the window come from lma_sum_v_monthly_revenue; the bucket the window cuts
-- is aggregated live over [cutoff, first full bucket) with a sargable range.
CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT s.lma_bucket AS month, s.order_count AS order_count, s.revenue AS revenue, s.paid_amount AS paid_amount, s.open_invoices AS open_invoices
FROM lma_sum_v_monthly_revenue s
WHERE CAST(CONCAT(s.lma_bucket, '-01') AS DATETIME) >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
UNION ALL
SELECT b.lma_bucket AS month, b.order_count AS order_count, b.revenue AS revenue, b.paid_amount AS paid_amount, s.open_invoices AS open_invoices
FROM (SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS lma_bucket, COUNT(*) AS order_count, SUM(o.total) AS revenue, SUM(CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END) AS paid_amount
      FROM orders AS o LEFT JOIN invoices AS i ON i.order_id = o.id
      WHERE o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH) AND o.created_at < CAST(CONCAT(DATE_FORMAT(DATE_SUB(NOW(), INTERVAL 24 MONTH), '%Y-%m'), '-01') AS DATETIME) + INTERVAL (DATE_SUB(NOW(), INTERVAL 24 MONTH) > CAST(CONCAT(DATE_FORMAT(DATE_SUB(NOW(), INTERVAL 24 MONTH), '%Y-%m'), '-01') AS DATETIME)) MONTH
      GROUP BY DATE_FORMAT(o.created_at, '%Y-%m')) b
JOIN lma_sum_v_monthly_revenue s ON s.lma_bucket = b.lma_bucket;
DROP PROCEDURE IF EXISTS sp_monthly_revenue_report;
DELIMITER //
CREATE PROCEDURE sp_monthly_revenue_report(IN p_year INT)
BEGIN
  SELECT CAST(v.month AS CHAR(7)) AS month,
         CAST(v.revenue AS DECIMAL(12,2)) AS revenue,
         CAST(v.paid_amount AS DECIMAL(12,2)) AS paid,
         CAST(v.open_invoices AS SIGNED) AS open_invoices,
         CAST(s.x_customers AS SIGNED) AS customers
  FROM v_monthly_revenue v JOIN lma_sum_v_monthly_revenue s ON s.lma_bucket = v.month
  WHERE LEFT(v.month, 4) = p_year
  ORDER BY month;
END //
DELIMITER ;
