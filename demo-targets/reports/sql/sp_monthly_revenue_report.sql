-- Builds the monthly revenue report for one year, row by row (legacy style).
DELIMITER //
CREATE PROCEDURE sp_monthly_revenue_report(IN p_year INT)
BEGIN
  DECLARE done INT DEFAULT 0;
  DECLARE v_month VARCHAR(7);
  DECLARE v_revenue DECIMAL(12,2);
  DECLARE v_paid DECIMAL(12,2);
  DECLARE v_open INT;
  DECLARE month_cursor CURSOR FOR
    SELECT month, revenue, paid_amount, open_invoices FROM v_monthly_revenue WHERE LEFT(month, 4) = p_year;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;

  DROP TEMPORARY TABLE IF EXISTS tmp_monthly_report;
  CREATE TEMPORARY TABLE tmp_monthly_report (
    month VARCHAR(7), revenue DECIMAL(12,2), paid DECIMAL(12,2), open_invoices INT, customers INT
  );

  OPEN month_cursor;
  read_loop: LOOP
    FETCH month_cursor INTO v_month, v_revenue, v_paid, v_open;
    IF done THEN
      LEAVE read_loop;
    END IF;
    INSERT INTO tmp_monthly_report
      SELECT v_month, v_revenue, v_paid, v_open,
             (SELECT COUNT(DISTINCT user_id) FROM orders WHERE DATE_FORMAT(created_at, '%Y-%m') = v_month);
  END LOOP;
  CLOSE month_cursor;

  SELECT * FROM tmp_monthly_report ORDER BY month;
END //
DELIMITER ;
