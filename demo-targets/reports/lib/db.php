<?php
function reports_db() {
    $link = mysql_connect('localhost', 'reports', getenv('REPORTS_DB_PASS'));
    mysql_select_db('shop', $link);
    return $link;
}
