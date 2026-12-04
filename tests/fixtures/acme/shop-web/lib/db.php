<?php
function db_connect() {
    $link = mysql_connect(DB_HOST, 'shop', getenv('SHOP_DB_PASS'));
    mysql_select_db('acme', $link);
    return $link;
}
