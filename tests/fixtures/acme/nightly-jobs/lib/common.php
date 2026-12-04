<?php
define('BILLING_URL', 'http://billing.acme.local');

function jobs_db() {
    $link = mysql_connect('localhost', 'jobs', getenv('JOBS_DB_PASS'));
    mysql_select_db('acme', $link);
    return $link;
}

function send_reminder_email($to, $amount) {
    mail($to, 'Invoice overdue', 'You owe ' . $amount);
}
