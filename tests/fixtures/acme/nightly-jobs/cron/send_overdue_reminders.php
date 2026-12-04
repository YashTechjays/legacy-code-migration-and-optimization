<?php
require dirname(__FILE__) . '/../lib/common.php';

$link = jobs_db();
$sql = "SELECT i.id, i.amount, u.email FROM invoices i JOIN users u ON u.id = i.user_id "
     . "WHERE i.status = 'open' AND i.due_date < CURDATE()";
$res = mysql_query($sql, $link);
while ($row = mysql_fetch_assoc($res)) {
    send_reminder_email($row['email'], $row['amount']);
    mysql_query("INSERT INTO reminder_log (invoice_id, sent_at) VALUES (" . $row['id'] . ", NOW())", $link);
    file_get_contents(BILLING_URL . '/api/reminders.php?id=' . $row['id']);
}
