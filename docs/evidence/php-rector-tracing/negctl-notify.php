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
    // Negative control: a function the graph cannot have (declared inside eval).
    if (!function_exists('notify_audit')) {
        eval('function notify_audit($id) { return $id; }');
    }
    notify_audit($order_id);
    error_log('SMS for order ' . $order_id);
}
