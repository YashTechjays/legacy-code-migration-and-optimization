-- lma ladder step (d) for report monthly_revenue: change log + triggers that feed the
-- cache invalidation (every writer, legacy apps included). REVIEWED MIGRATION SCRIPT.

CREATE TABLE IF NOT EXISTS lma_change_log (id BIGINT AUTO_INCREMENT PRIMARY KEY, table_name VARCHAR(64) NOT NULL, changed_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6));
CREATE TRIGGER lma_cl_invoices_ai AFTER INSERT ON `invoices` FOR EACH ROW INSERT INTO lma_change_log (table_name) VALUES ('invoices');
CREATE TRIGGER lma_cl_invoices_au AFTER UPDATE ON `invoices` FOR EACH ROW INSERT INTO lma_change_log (table_name) VALUES ('invoices');
CREATE TRIGGER lma_cl_invoices_ad AFTER DELETE ON `invoices` FOR EACH ROW INSERT INTO lma_change_log (table_name) VALUES ('invoices');
CREATE TRIGGER lma_cl_orders_ai AFTER INSERT ON `orders` FOR EACH ROW INSERT INTO lma_change_log (table_name) VALUES ('orders');
CREATE TRIGGER lma_cl_orders_au AFTER UPDATE ON `orders` FOR EACH ROW INSERT INTO lma_change_log (table_name) VALUES ('orders');
CREATE TRIGGER lma_cl_orders_ad AFTER DELETE ON `orders` FOR EACH ROW INSERT INTO lma_change_log (table_name) VALUES ('orders');
