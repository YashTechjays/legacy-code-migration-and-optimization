<?php
require dirname(__FILE__) . '/../lib/db.php';

$link = reports_db();
$sql = "SELECT o.id, o.total, i.status AS invoice_status FROM orders o "
     . "LEFT JOIN invoices i ON i.order_id = o.id WHERE o.created_at >= CURDATE() - INTERVAL 1 DAY";
$res = mysql_query($sql, $link);
$fh = fopen('/var/reports/revenue-' . date('Y-m-d') . '.csv', 'w');
while ($row = mysql_fetch_assoc($res)) {
    fputcsv($fh, $row);
}
fclose($fh);
