<?php
function notify_customer($order_id, $channel) {
    // The channel comes from the user's session at runtime ('email', 'sms', ...).
    $handler = 'notify_by_' . $channel;
    $handler($order_id);
}

function notify_by_email($order_id) {
    mail('orders@example.com', 'Order ' . $order_id, 'Thanks for your order');
}

function notify_by_sms($order_id) {
    error_log('SMS for order ' . $order_id);
}
