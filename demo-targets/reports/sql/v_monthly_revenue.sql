-- Monthly revenue per calendar month (last 24 months), used by the monthly revenue report.
-- Synthetic legacy SQL: deliberately slow (see EXPECTED.md Q4).
CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS month,
       COUNT(*) AS order_count,
       SUM(o.total) AS revenue,
       SUM(CASE WHEN i.status = 'paid' THEN i.amount ELSE 0 END) AS paid_amount,
       (SELECT COUNT(*)
          FROM invoices i2
          JOIN orders o2 ON o2.id = i2.order_id
         WHERE i2.status = 'open'
           AND DATE_FORMAT(o2.created_at, '%Y-%m') = DATE_FORMAT(o.created_at, '%Y-%m')) AS open_invoices
FROM orders o
LEFT JOIN invoices i ON i.order_id = o.id
WHERE o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
GROUP BY DATE_FORMAT(o.created_at, '%Y-%m');
