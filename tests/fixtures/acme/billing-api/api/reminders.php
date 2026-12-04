<?php
require_once __DIR__ . '/../inc/db.php';
require_once __DIR__ . '/../inc/invoice.php';

Invoices::markReminded((int) $_GET['id']);
echo json_encode(array('ok' => true));
