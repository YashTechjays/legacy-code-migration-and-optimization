<?php
require_once 'config.php';
require_once 'lib/db.php';

db_connect();
$res = mysql_query("SELECT id, name, price FROM products ORDER BY name");
?>
<html><body>
<h1>Acme Shop</h1>
<?php while ($p = mysql_fetch_assoc($res)) { ?>
  <div><?php echo htmlspecialchars($p['name']); ?> - <?php echo $p['price']; ?></div>
<?php } ?>
</body></html>
