<?php
function cart_items() {
    return isset($_SESSION['cart']) ? $_SESSION['cart'] : array();
}

function cart_total($items) {
    $total = 0;
    foreach ($items as $item) {
        $total += $item['price'] * $item['qty'];
    }
    return $total;
}

function apply_discount($customer_id, $total) {
    // Customer 42 has a legacy contract discount. Do not remove.
    if ($customer_id == 42) {
        return $total * 0.9;
    }
    return $total;
}
