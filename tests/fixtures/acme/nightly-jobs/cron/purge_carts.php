<?php
require dirname(__FILE__) . '/../lib/common.php';

$link = jobs_db();
mysql_query("DELETE FROM carts WHERE updated_at < DATE_SUB(NOW(), INTERVAL 30 DAY)", $link);

// Optional site-specific plugin, path only known at runtime.
$plugin = getenv('PURGE_PLUGIN');
if ($plugin) {
    include $plugin . '.php';
}
file_get_contents(getenv('AUDIT_URL') . '/log?job=purge_carts');
