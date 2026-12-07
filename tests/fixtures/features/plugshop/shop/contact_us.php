<?php
require('includes/application_top.php');
$m = new mailer();
$m->send($_POST['email']);
$GLOBALS['log']->flush();
db_query("insert into contacts (message) values ('" . $_POST['message'] . "')");
echo 'Thank you';
