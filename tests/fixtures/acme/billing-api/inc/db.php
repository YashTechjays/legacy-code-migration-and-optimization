<?php
function billing_db() {
    static $pdo = null;
    if ($pdo === null) {
        $pdo = new PDO('mysql:host=localhost;dbname=acme', 'billing', getenv('BILLING_DB_PASS'));
    }
    return $pdo;
}
