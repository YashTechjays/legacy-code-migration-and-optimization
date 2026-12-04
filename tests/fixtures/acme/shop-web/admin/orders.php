<?php
require_once dirname(__FILE__) . '/../config.php';
require_once dirname(__FILE__) . '/../lib/db.php';

function list_orders() {
    $res = mysql_query("SELECT o.id, o.total, o.status, u.email FROM orders o JOIN users u ON u.id = o.user_id ORDER BY o.id DESC");
    $rows = array();
    while ($row = mysql_fetch_assoc($res)) {
        $rows[] = $row;
    }
    return $rows;
}

function cancel_order($id) {
    mysql_query("UPDATE orders SET status = 'cancelled' WHERE id = " . intval($id));
}

db_connect();
$action = isset($_GET['action']) ? $_GET['action'] : 'list';
switch ($action) {
    case 'cancel':
        cancel_order($_GET['id']);
        header('Location: orders.php');
        break;
    case 'list':
    default:
        foreach (list_orders() as $o) {
            echo '<tr><td>' . $o['id'] . '</td><td>' . $o['email'] . '</td></tr>';
        }
}
