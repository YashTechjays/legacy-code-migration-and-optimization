<?php
session_start();
require_once 'config.php';
require_once 'lib/db.php';
require_once 'lib/cart.php';
require_once 'lib/billing_client.php';

function place_order($user_id, $items) {
    db_connect();
    $total = apply_discount($user_id, cart_total($items));
    mysql_query("INSERT INTO orders (user_id, total, status) VALUES ($user_id, $total, 'new')");
    $order_id = mysql_insert_id();
    foreach ($items as $item) {
        mysql_query("INSERT INTO order_items (order_id, product_id, qty, price) VALUES ($order_id, "
            . $item['product_id'] . ", " . $item['qty'] . ", " . $item['price'] . ")");
    }
    billing_create_invoice($order_id, $total);
    return $order_id;
}

if ($_SERVER['REQUEST_METHOD'] == 'POST') {
    $order_id = place_order($_SESSION['user_id'], cart_items());
    unset($_SESSION['cart']);
    header('Location: thanks.php?id=' . $order_id);
    exit;
}
?>
<html><body>
<h1>Checkout</h1>
<form method="post"><button>Place order</button></form>
</body></html>
