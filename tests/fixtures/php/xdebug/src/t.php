<?php
function a($x)
{
    $h = "b_" . $x;
    return $h(1);
}

function b_one($n)
{
    return strlen("ab") + $n;
}

class K
{
    function m()
    {
        return a("one");
    }

    static function s()
    {
        return 2;
    }
}

$k = new K();
echo $k->m() + K::s();
