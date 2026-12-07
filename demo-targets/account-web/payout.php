<?php
session_start();
require_once 'config.php';
require_once 'lib/db.php';
require_once 'lib/payouts.php';

if (empty($_SESSION['user_id'])) {
    header('Location: login.php');
    exit;
}
header('Content-Type: application/json');
if ($_SERVER['REQUEST_METHOD'] != 'POST') {
    echo json_encode(array('error' => 'use POST'));
    exit;
}
$amount = round((float) $_POST['amount'], 2);
if ($amount <= 0 || $amount > 500) {
    http_response_code(400);
    echo json_encode(array('error' => 'amount must be more than 0 and at most 500'));
    exit;
}
$user_id = (int) $_SESSION['user_id'];
$ref = request_payout($user_id, $amount);
account_db();
$status = $ref === null ? 'queued' : 'sent';
$ref_sql = $ref === null ? 'NULL' : "'" . mysql_real_escape_string($ref) . "'";
mysql_query("INSERT INTO payouts (user_id, amount, provider_ref, status, created_at) VALUES ($user_id, $amount, $ref_sql, '$status', NOW())");
echo json_encode(array('payout_id' => mysql_insert_id(), 'status' => $status, 'amount' => $amount));
