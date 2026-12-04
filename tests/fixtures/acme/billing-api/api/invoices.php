<?php
require_once __DIR__ . '/../inc/db.php';
require_once __DIR__ . '/../inc/invoice.php';

header('Content-Type: application/json');
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $id = create_invoice((int) $_POST['order_id'], (float) $_POST['amount']);
    echo json_encode(array('invoice_id' => $id));
} else {
    echo json_encode(get_invoice((int) $_GET['id']));
}
