<?php
function db_query($sql) {
    return mysql_query($sql);
}

function cfg_select_option($values, $key) {
    return implode(',', $values) . $key;
}

function dead_helper($x) {
    return $x * 2;
}
