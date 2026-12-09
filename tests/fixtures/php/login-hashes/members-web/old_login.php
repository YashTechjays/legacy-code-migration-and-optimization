<?php
session_start();
require_once 'config.php';
require_once 'lib/db.php';

if ($_SERVER['REQUEST_METHOD'] == 'POST') {
    members_db();
    $username = mysql_real_escape_string($_POST['username']);
    $res = mysql_query("SELECT id, salt, password_hash FROM old_members WHERE username = '$username'");
    $row = mysql_fetch_assoc($res);
    if ($row && $row['password_hash'] === md5($row['salt'] . $_POST['password'])) {
        $_SESSION['old_member_id'] = $row['id'];
        header('Content-Type: application/json');
        echo json_encode(array('ok' => true, 'member' => $row['id']));
        exit;
    }
    http_response_code(401);
    header('Content-Type: application/json');
    echo json_encode(array('ok' => false));
    exit;
}
http_response_code(405);
