<?php
session_start();
require_once 'config.php';
require_once 'lib/db.php';

if ($_SERVER['REQUEST_METHOD'] == 'POST') {
    members_db();
    $username = mysql_real_escape_string($_POST['username']);
    $password = $_POST['password'];
    $res = mysql_query("SELECT id, password_hash FROM members WHERE username = '$username'");
    $row = mysql_fetch_assoc($res);
    if ($row && password_verify($password, $row['password_hash'])) {
        $_SESSION['member_id'] = $row['id'];
        mysql_query("UPDATE members SET failed_logins = 0 WHERE id = " . $row['id']);
        header('Content-Type: application/json');
        echo json_encode(array('ok' => true, 'member' => $row['id']));
        exit;
    }
    if ($row) {
        mysql_query("UPDATE members SET failed_logins = failed_logins + 1 WHERE id = " . $row['id']);
    }
    http_response_code(401);
    header('Content-Type: application/json');
    echo json_encode(array('ok' => false));
    exit;
}
http_response_code(405);
