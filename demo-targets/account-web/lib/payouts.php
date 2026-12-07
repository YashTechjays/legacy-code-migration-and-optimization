<?php
// The payout provider is reached over HTTPS; its address is built from constants.
function payout_api($path, $fields) {
    $ch = curl_init(PAYOUT_URL . $path);
    curl_setopt($ch, CURLOPT_POST, true);
    curl_setopt($ch, CURLOPT_POSTFIELDS, http_build_query($fields));
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 5);
    $body = curl_exec($ch);
    $ok = $body !== false && curl_getinfo($ch, CURLINFO_HTTP_CODE) == 200;
    curl_close($ch);
    return $ok ? json_decode($body, true) : null;
}

function request_payout($user_id, $amount) {
    $resp = payout_api('/payouts', array(
        'account' => 'acct-' . $user_id,
        'amount' => number_format($amount, 2, '.', ''),
    ));
    return isset($resp['id']) ? $resp['id'] : null;
}
