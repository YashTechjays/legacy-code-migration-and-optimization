<?php
function db_connect() {
    $link = mysql_connect(DB_HOST, DB_USER, DB_PASS);
    mysql_select_db('shop', $link);
    return $link;
}
