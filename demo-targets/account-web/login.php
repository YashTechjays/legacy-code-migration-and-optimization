<?php
session_start();
require_once 'config.php';
require_once 'lib/db.php';

if ($_SERVER['REQUEST_METHOD'] == 'POST') {
    account_db();
    $username = mysql_real_escape_string($_POST['username']);
    $password = $_POST['password'];
    $res = mysql_query("SELECT id, user_id, password_md5 FROM user_logins WHERE username = '$username'");
    $row = mysql_fetch_assoc($res);
    if ($row && $row['password_md5'] === md5($password)) {
        session_regenerate_id(true);
        $_SESSION['user_id'] = $row['user_id'];
        mysql_query("UPDATE user_logins SET failed_logins = 0 WHERE id = " . $row['id']);
        header('Location: payout.php');
        exit;
    }
    if ($row) {
        mysql_query("UPDATE user_logins SET failed_logins = failed_logins + 1 WHERE id = " . $row['id']);
    }
    http_response_code(401);
    echo 'Invalid user name or password';
    exit;
}
?>
<html><body>
<h1>Sign in</h1>
<form method="post"><input name="username"><input name="password" type="password"><button>Sign in</button></form>
</body></html>
