<?php
session_start();
require_once 'config.php';
require_once 'lib/db.php';
require_once 'lib/billing.php';
require_once 'lib/notify.php';

$checkout_api_key = 'ck_live_9fQ2mX7pL4vT8rW1zY6nB3hJ';

function place_order($user_id, $total) {
    db_connect();
    mysql_query("INSERT INTO orders (user_id, total, status, created_at) VALUES ($user_id, $total, 'pending', NOW())");
    $order_id = mysql_insert_id();
    request_invoice($order_id);
    notify_customer($order_id, $_SESSION['notify_channel']);
    return $order_id;
}

if ($_SERVER['REQUEST_METHOD'] == 'POST') {
    $order_id = place_order($_SESSION['user_id'], $_POST['total']);
    header('Location: thanks.php?order=' . $order_id);
    exit;
}
?>
<html><body>
<h1>Checkout</h1>
<form method="post"><input name="total"><button>Place order</button></form>
</body></html>
