<?php
require('includes/application_top.php');
$m = new mailer();
$m->send($_GET['customer']);
db_query("update orders set status = 'shipped' where id = " . (int)$_GET['id']);
echo 'Order updated';
