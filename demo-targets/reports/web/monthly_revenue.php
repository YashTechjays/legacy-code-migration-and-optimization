<?php
require dirname(__FILE__) . '/../lib/db.php';

$link = reports_db();
$year = isset($_GET['year']) ? (int) $_GET['year'] : (int) date('Y');
$res = mysql_query("CALL sp_monthly_revenue_report(" . $year . ")", $link);
echo "<h1>Monthly revenue " . $year . "</h1><table>";
while ($row = mysql_fetch_assoc($res)) {
    echo "<tr><td>" . implode("</td><td>", $row) . "</td></tr>";
}
echo "</table>";
