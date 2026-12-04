<?php
require_once __DIR__ . '/../inc/db.php';

function create_invoice($order_id) {
    $db = billing_db();
    $stmt = $db->prepare('SELECT user_id, total FROM orders WHERE id = ?');
    $stmt->execute(array($order_id));
    $order = $stmt->fetch();
    $ins = $db->prepare("INSERT INTO invoices (order_id, user_id, amount, status) VALUES (?, ?, ?, 'open')");
    $ins->execute(array($order_id, $order['user_id'], $order['total']));
    return $db->lastInsertId();
}

header('Content-Type: application/json');
$invoice_id = create_invoice((int) $_POST['order_id']);
echo json_encode(array('invoice_id' => $invoice_id));
