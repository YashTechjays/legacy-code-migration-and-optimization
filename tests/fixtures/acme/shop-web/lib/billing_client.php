<?php
function billing_create_invoice($order_id, $amount) {
    $ch = curl_init(BILLING_API_URL . '/api/invoices.php');
    curl_setopt($ch, CURLOPT_POST, true);
    curl_setopt($ch, CURLOPT_POSTFIELDS, http_build_query(array('order_id' => $order_id, 'amount' => $amount)));
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    $resp = curl_exec($ch);
    curl_close($ch);
    return json_decode($resp, true);
}
